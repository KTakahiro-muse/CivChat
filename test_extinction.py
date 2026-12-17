import copy
import unittest

import engine as e
import extinction as ex
import governance as gov
import history_base as hb
import institution_archives as ia
import institutions as inst
import run_compare
import structural_evolution as se


def synthetic_world(on=True):
    w = {
        'period': 7,
        'event_seq': 0, 'events': [],
        'actors': {
            '01': {'type': 'person', 'alive': False},
            '02': {'type': 'person', 'alive': True},
            '03': {'type': 'person', 'alive': False},
            'bg': {'type': 'background', 'alive': False},
        },
        'beliefs': {
            '01': {'hypotheses': {
                'hyp:01:1:1': {'status': 'held'},
                'hyp:01:2:1': {'status': 'candidate'},
                'hyp:01:3:1': {'status': 'dormant'}}},
            '02': {'hypotheses': {'hyp:02:1:1': {'status': 'held'}}},
        },
        'emotion_records': {'01': [{'period': 1}, {'period': 2}],
                            '03': []},
        'affect_state': {'01': {'vector': {}}},
        'institutions': {
            'a': {'status': 'dissolved', 'closed': 5,
                  'close_reason': 'inactive_members',
                  'history': [{'period': 3}, {'period': 4}],
                  'motions': [{'field': 'dues', 'period': 3}]},
            'b': {'status': 'merged', 'closed': 6,
                  'close_reason': 'overlap', 'merged_into': 'a',
                  'history': [{'period': 2}],
                  'motions': []},
            'c': {'status': 'active', 'history': [], 'motions': []},
        },
    }
    if on:
        hb.configure(w, True)
    return w


class EnumerationTests(unittest.TestCase):
    def test_enumerate_person(self):
        w = synthetic_world()
        row = ex.enumerate_person(w, '01')
        self.assertEqual(row['belief_hypotheses'], 3)
        # No transmission/report marker exists in the current rows, so
        # every held hypothesis is a lost candidate (module header).
        self.assertEqual(row['belief_lost_candidates'], 3)
        self.assertEqual(row['belief_by_status'],
                         {'held': 1, 'candidate': 1, 'dormant': 1})
        self.assertEqual(row['emotion_records'], 2)
        self.assertTrue(row['affect_state'])
        row = ex.enumerate_person(w, '03')
        self.assertEqual(row['belief_hypotheses'], 0)
        self.assertEqual(row['emotion_records'], 0)
        self.assertFalse(row['affect_state'])

    def test_enumerate_institution_distinguishes_loss_and_transfer(self):
        w = synthetic_world()
        row = ex.enumerate_institution(w, 'a')
        self.assertEqual(row['kind'], 'loss_candidate')
        self.assertEqual((row['archive_history'], row['archive_motions']),
                         (2, 1))
        row = ex.enumerate_institution(w, 'b')
        self.assertEqual(row['kind'], 'transfer_candidate')
        self.assertEqual(row['merged_into'], 'a')
        self.assertEqual((row['archive_history'], row['archive_motions']),
                         (1, 0))

    def test_enumeration_is_pure(self):
        w = synthetic_world()
        before = copy.deepcopy(w)
        ex.enumerate_all(w)
        self.assertEqual(w, before)


class SweepTests(unittest.TestCase):
    def test_sweep_records_once_per_bearer(self):
        w = synthetic_world()
        appended = ex.sweep(w)
        self.assertEqual(len(appended), 4)  # 01, 03, a, b
        holders = {(x['holder_kind'], x['holder']) for x in appended}
        self.assertEqual(holders, {('person', '01'), ('person', '03'),
                                   ('institution', 'a'),
                                   ('institution', 'b')})
        for entry in appended:
            self.assertEqual(entry['period'], 7)
        self.assertEqual(ex.sweep(w), [])  # resume-safe: no duplicates
        self.assertEqual(len(ex.entries(w)), 4)
        # The sweep also drove the other P1b recordings.
        self.assertIn('emotion_traits', w)
        self.assertIn('institution_archives', w)

    def test_sweep_off_records_nothing(self):
        w = synthetic_world(on=False)
        self.assertEqual(ex.sweep(w), [])
        for key in hb.RECORD_KEYS:
            self.assertNotIn(key, w)

    def test_sweep_changes_no_holdings(self):
        w = synthetic_world()
        before = copy.deepcopy(
            {k: w[k] for k in ('beliefs', 'emotion_records',
                               'affect_state', 'institutions', 'actors')})
        ex.sweep(w)
        after = {k: w[k] for k in before}
        self.assertEqual(before, after)


class ArchiveTests(unittest.TestCase):
    def test_build_and_record(self):
        w = synthetic_world()
        entry = ia.build_archive('a', w['institutions']['a'])
        self.assertEqual(entry['motions'][0]['motion_id'], 'a:M1')
        self.assertEqual(ia.counts(entry), (2, 1))
        store = ia.record(w)
        self.assertEqual(store['a'], entry)
        self.assertEqual(ia.for_institution(w, 'a'), entry)
        self.assertIsNone(ia.for_institution(w, 'zzz'))
        again = ia.record(w)
        self.assertEqual(again, store)  # idempotent rebuild

    def test_record_off(self):
        w = synthetic_world(on=False)
        self.assertIsNone(ia.record(w))
        self.assertNotIn(ia.RECORD_KEY, w)
        self.assertIn(ia.RECORD_KEY, hb.RECORD_KEYS)


def make_world(on):
    w = e.init(42, 44)
    w['social_dynamics_version'] = 1
    se.configure(w)
    if on:
        hb.configure(w, True)
    e.begin(w)
    inst.found(w, '01', 'a', dict(op='organize', kind='mutual_aid',
                                  dues_cents=10), e.log)
    g = w['institutions']['a']
    g['members'] = ['01', '02', '03']
    g['history'] = [dict(period=1, contributors=3, transfers=0,
                         distributed=0, balance=0)]
    return w, g


class HarnessNonInterferenceTests(unittest.TestCase):
    def strip(self, w):
        w = copy.deepcopy(w)
        rows = w.get('residual_log', [])
        w['residual_log'] = [x for x in rows
                             if x['kind'] != 'decision_record']
        return w

    def drive(self, w, g, sweep):
        refs = [hb.history_ref('a', 1)]
        self.assertTrue(gov.propose(w, e, '01', 'a', 'dues', 5,
                                    'ordinary', refs=refs))
        p = None
        target = w['period'] + 8
        for _ in range(80):
            if w['period'] >= target:
                break
            p, _ok = e.step(w, p)
            if sweep:
                ex.sweep(w)
        self.assertGreaterEqual(w['period'], target)

    def test_sweep_non_interference_and_ref_soundness(self):
        off, g_off = make_world(False)
        on, g_on = make_world(True)
        self.drive(off, g_off, sweep=False)
        self.drive(on, g_on, sweep=True)
        # The on-world recorded all three P1b layers; the off-world none.
        for key in ('emotion_traits', 'institution_archives',
                    'extinction_log'):
            self.assertIn(key, on)
            self.assertNotIn(key, off)
        events = run_compare.compare_events(off['events'], on['events'])
        self.assertTrue(events['equal'], events)
        world = run_compare.compare_worlds(
            self.strip(off), self.strip(on), exclude=hb.RECORD_KEYS)
        self.assertTrue(world['equal'], world)
        # Every ref in the record layer is sound (100%).
        self.assertEqual(
            hb.check_refs(on, hb.all_recorded_refs(on), on['period']),
            [])
        # The recorded archive mirrors the institution's append-only state.
        entry = ia.for_institution(on, 'a')
        self.assertEqual(entry['history'],
                         on['institutions']['a']['history'])
        self.assertEqual(len(entry['motions']),
                         len(on['institutions']['a']['motions']))
        for index, motion in enumerate(entry['motions']):
            self.assertEqual(motion['motion_id'],
                             hb.motion_id('a', index))


if __name__ == '__main__':
    unittest.main()
