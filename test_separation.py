"""Item 28: separation window (plan section 4, separation sub-unit).

The declaration lives in the world (w['separation_window']) and is
stored at configure time. Periods are journal periods (1-based):
active while START <= period < END. While active, engine.py suppresses
the pair's travel at the destination decision and the pair's postal
exchange; the opening/closing is journalled as 'separation_window'
events. No declaration: nothing is ever suppressed.
"""
import random
import unittest

import engine as e
import separation

SITES = {'リュセ市': {}, 'ヴァルノ王都': {}, 'セリカ港': {}}
A, B, C = 'リュセ市', 'ヴァルノ王都', 'セリカ港'


def world(period=0, decl=None):
    w = {'period': period, 'sites': dict(SITES)}
    if decl is not None:
        w['separation_window'] = decl
    return w


DECL = {'sites': [A, B], 'start': 21, 'end': 61}


class Configure(unittest.TestCase):
    def test_stores_declaration(self):
        w = world()
        out = separation.configure(w, A, B, '21', '61')
        self.assertEqual(out, DECL)
        self.assertEqual(w['separation_window'], DECL)

    def test_rejects_same_site(self):
        with self.assertRaises(ValueError):
            separation.configure(world(), A, A, 21, 61)

    def test_rejects_unknown_site(self):
        with self.assertRaises(ValueError):
            separation.configure(world(), A, '無い市', 21, 61)

    def test_rejects_bad_range(self):
        for start, end in ((0, 61), (21, 21), (61, 21)):
            with self.assertRaises(ValueError, msg=(start, end)):
                separation.configure(world(), A, B, start, end)

    def test_rejects_non_integer_bounds(self):
        with self.assertRaises(ValueError):
            separation.configure(world(), A, B, 'x', 61)


class WindowLogic(unittest.TestCase):
    def test_active_boundaries(self):
        # journal period = w['period'] + 1; window is 21 <= p < 61,
        # i.e. journal periods 21..60 (the 40 periods of the plan).
        for period, expected in ((19, False), (20, True), (59, True),
                                 (60, False), (61, False)):
            w = world(period=period, decl=dict(DECL))
            self.assertEqual(separation.active(w), expected, period)

    def test_no_declaration_never_active(self):
        w = world(period=30)
        self.assertFalse(separation.active(w))
        self.assertFalse(separation.blocks(w, A, B))

    def test_pair_matching(self):
        w = world(period=30, decl=dict(DECL))
        self.assertTrue(separation.blocks(w, A, B))
        self.assertTrue(separation.blocks(w, B, A))
        self.assertFalse(separation.blocks(w, A, C))
        self.assertFalse(separation.blocks(w, A, A))

    def test_blocks_only_inside_window(self):
        w = world(period=10, decl=dict(DECL))
        self.assertFalse(separation.blocks(w, A, B))


class SeasonStartEvents(unittest.TestCase):
    def collect(self, w):
        seen = []
        separation.season_start(w, lambda w_, kind, **kw: seen.append((kind, kw)))
        return seen

    def test_open_and_close(self):
        open_seen = self.collect(world(period=20, decl=dict(DECL)))
        self.assertEqual(len(open_seen), 1)
        kind, kw = open_seen[0]
        self.assertEqual(kind, 'separation_window')
        self.assertEqual(kw['phase'], 'open')
        self.assertEqual(kw['sites'], [A, B])
        close_seen = self.collect(world(period=60, decl=dict(DECL)))
        self.assertEqual(len(close_seen), 1)
        self.assertEqual(close_seen[0][1]['phase'], 'close')

    def test_quiet_outside_boundaries(self):
        for period in (0, 19, 21, 59, 61):
            self.assertEqual(self.collect(world(period=period, decl=dict(DECL))), [], period)

    def test_quiet_without_declaration(self):
        self.assertEqual(self.collect(world(period=20)), [])


class ExchangeSuppression(unittest.TestCase):
    """The engine-level decision point: a postal exchange between the
    pair does not take place while the window is active."""

    def begun_world(self):
        w = e.init(42, 44)
        e.begin(w)
        return w

    def pair_actors(self, w):
        org = next(k for k, a in w['actors'].items()
                   if a['type'] == 'organization' and a['location'] == B)
        person = next(k for k, a in w['actors'].items()
                      if a['type'] == 'person' and a['location'] == A
                      and e.amount(w, k) >= 100)
        return person, org

    class ZeroRng:
        def random(self):
            return 0.0

    def run_exchange(self, w, k, j):
        original = e.postal_contact
        e.postal_contact = lambda w_, k_, r_: (j, False)
        try:
            before = w['event_counts'].get('exchange', 0)
            result = e.exchange(w, k, 'trade', self.ZeroRng())
            after = w['event_counts'].get('exchange', 0)
            return result, after - before
        finally:
            e.postal_contact = original

    def test_postal_exchange_suppressed_inside_window(self):
        w = self.begun_world()
        k, j = self.pair_actors(w)
        separation.configure(w, A, B, 1, 10 ** 9)
        result, logged = self.run_exchange(w, k, j)
        self.assertIsNone(result)
        self.assertEqual(logged, 0)

    def test_postal_exchange_proceeds_outside_window(self):
        w = self.begun_world()
        k, j = self.pair_actors(w)
        separation.configure(w, A, B, 10 ** 6, 10 ** 6 + 10)
        result, logged = self.run_exchange(w, k, j)
        self.assertEqual(logged, 1)


if __name__ == '__main__':
    unittest.main()
