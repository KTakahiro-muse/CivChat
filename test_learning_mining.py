import random
import unittest

import learning
import learning_mining as lm


def fake_rng(w, key):
    return random.Random(f"{w['seed']}:{key}")


class FakeLog:
    def __init__(self):
        self.events = []
        self._seq = 0

    def __call__(self, w, kind, **kw):
        self._seq += 1
        ev = {'id': self._seq, 'period': w['period'] + 1, 'kind': kind}
        ev.update(kw)
        self.events.append(ev)
        return ev


def make_world(seed=40001, learning_on=True):
    w = {'seed': seed, 'period': 0, 'event_seq': 0, 'events': [],
         'residuals': [], 'value_history': [], 'mining_lab': {'trials': []}}
    if learning_on:
        learning.configure(w, True)
    return w


def add_trial(w, actor, season, o, r, original, chars=1):
    fmt = f'0{chars}b'
    row = {'period': season + 1, 'actor': actor, 'device': 'D001',
           'protocol': 'calibration', 'family': 'calibration',
           'target': 't', 'chars': chars, 'status': 'observed',
           'observed': format(int(round(o * (2 ** chars - 1))), fmt),
           'realized': format(int(round(r * (2 ** chars - 1))), fmt),
           'original': original, 'cost': 0.0}
    lm.annotate(w, row, fake_rng)
    w['mining_lab']['trials'].append(row)
    return row


def run_season(w, log, season):
    w['period'] = season
    return lm.season_end(w, fake_rng, log)


REVERSED = [(0.0, 1.0), (1.0, 0.0), (0.0, 1.0)]


class TestOutcomeScope(unittest.TestCase):
    def test_binary(self):
        row = {'status': 'observed', 'family': 'calibration', 'chars': 1,
               'observed': '1', 'realized': '0'}
        self.assertEqual(lm.outcome(row), (1.0, 0.0))

    def test_multi_bit(self):
        row = {'status': 'observed', 'family': 'calibration', 'chars': 2,
               'observed': '10', 'realized': '01'}
        self.assertEqual(lm.outcome(row), (round(2 / 3, 12), round(1 / 3, 12)))

    def test_out_of_scope(self):
        base = {'status': 'observed', 'family': 'calibration', 'chars': 1,
                'observed': '1', 'realized': '0'}
        for change in ({'status': 'no_record'}, {'family': 'ordinary'},
                       {'observed': '高'}, {'observed': None},
                       {'chars': 2}, {'realized': 'x'}):
            row = dict(base)
            row.update(change)
            self.assertIsNone(lm.outcome(row), change)


class TestAnnotate(unittest.TestCase):
    def test_disabled_is_noop(self):
        w = make_world(learning_on=False)
        row = {'period': 1, 'actor': '01', 'family': 'calibration',
               'chars': 1, 'status': 'observed', 'observed': '1',
               'realized': '0', 'original': 'O1'}
        lm.annotate(w, row, fake_rng)
        self.assertNotIn('interpretation', row)
        self.assertNotIn('beliefs', w)

    def test_direct_before_adoption(self):
        w = make_world()
        log = FakeLog()
        row = add_trial(w, '01', 0, 1.0, 0.0, 'O1')
        self.assertEqual(row['method'], 'direct_read')
        self.assertEqual(row['interpretation'], 1.0)
        self.assertIsNone(row['belief_ref'])
        self.assertIn('explore', row)

    def test_corrected_after_adoption(self):
        w = make_world()
        log = FakeLog()
        seq = 0
        for season in range(3):
            for (o, r) in REVERSED:
                seq += 1
                add_trial(w, '01', season, o, r, f'O{seq}')
            run_season(w, log, season)
        store = w['beliefs']['01']
        active = store['active'][lm.DOMAIN_KEY]
        self.assertEqual(store['hypotheses'][active]['form'], [1.0, -1.0])
        row = add_trial(w, '01', 3, 1.0, 0.0, 'O99')
        if row['explore']:
            self.assertEqual(row['method'], 'direct_read')
        else:
            self.assertEqual(row['method'], 'corrected_read')
            self.assertEqual(row['belief_ref'], active)
            self.assertEqual(row['interpretation'], 0.0)


class TestSeasonEnd(unittest.TestCase):
    def test_adoption_and_reclassification(self):
        w = make_world()
        log = FakeLog()
        seq = 0
        for season in range(3):
            for (o, r) in REVERSED:
                seq += 1
                add_trial(w, '01', season, o, r, f'O{seq}')
            run_season(w, log, season)
        adopted = [e for e in log.events
                   if e['kind'] == 'belief.hypothesis_adopted']
        self.assertEqual(len(adopted), 1)
        self.assertEqual(adopted[0]['form'], [1.0, -1.0])
        reclass = [e for e in log.events
                   if e['kind'] == 'belief.trial_reclassified']
        self.assertTrue(reclass)
        originals = {t['original'] for t in w['mining_lab']['trials']}
        for e in reclass:
            self.assertIn(e['trial'], originals)
            self.assertEqual(e['actor'], '01')
        self.assertIn('belief_history', w)

    def test_idempotent_per_season(self):
        w = make_world()
        log = FakeLog()
        add_trial(w, '01', 0, 1.0, 0.0, 'O1')
        first = run_season(w, log, 0)
        n_events = len(log.events)
        second = run_season(w, log, 0)
        self.assertEqual(second, [])
        self.assertEqual(len(log.events), n_events)

    def test_disabled(self):
        w = make_world(learning_on=False)
        log = FakeLog()
        self.assertEqual(lm.season_end(w, fake_rng, log), [])
        self.assertNotIn('beliefs', w)


class TestProbeReplay(unittest.TestCase):
    """The measured (o, r) streams of the gemini_probe operators, periods
    1-8, replayed through the adapter: both main operators must adopt
    the complement form, as the premise check's counts predict."""

    STREAMS = {
        '01': [(1, 1.0, 0.0), (1, 1.0, 0.0), (2, 0.0, 1.0), (2, 1.0, 0.0),
               (2, 1.0, 0.0), (3, 1.0, 0.0), (3, 1.0, 0.0), (4, 0.0, 1.0),
               (4, 0.0, 1.0), (4, 1.0, 0.0), (5, 1.0, 0.0), (5, 1.0, 0.0),
               (6, 1.0, 0.0), (6, 1.0, 0.0), (6, 1.0, 0.0), (7, 0.0, 1.0),
               (7, 1.0, 0.0), (8, 0.0, 1.0), (8, 1.0, 0.0)],
        '02': [(1, 0.0, 1.0), (1, 1.0, 0.0), (2, 1.0, 0.0), (2, 1.0, 0.0),
               (3, 1.0, 0.0), (4, 0.0, 1.0), (4, 1.0, 0.0), (5, 0.0, 1.0),
               (5, 1.0, 0.0), (6, 1.0, 0.0), (6, 1.0, 0.0), (7, 0.0, 1.0),
               (7, 1.0, 0.0), (8, 1.0, 0.0)],
    }

    def test_both_operators_adopt_complement(self):
        w = make_world()
        log = FakeLog()
        seq = 0
        by_season = {}
        for actor, rows in self.STREAMS.items():
            for (period, o, r) in rows:
                by_season.setdefault(period - 1, []).append((actor, o, r))
        for season in range(8):
            for (actor, o, r) in by_season.get(season, []):
                seq += 1
                add_trial(w, actor, season, o, r, f'O{seq:06d}')
            run_season(w, log, season)
        for actor in ('01', '02'):
            store = w['beliefs'][actor]
            active = store['active'][lm.DOMAIN_KEY]
            self.assertEqual(store['hypotheses'][active]['form'],
                             [1.0, -1.0], actor)


if __name__ == '__main__':
    unittest.main()
