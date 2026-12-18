"""Tests for the P4 loss application (history_loss).

The loss policy attaches to P1b's extinction enumeration: beliefs of
a dead bearer are lost (removed, with the loss itself recorded as a
trace), a dissolved institution's archive is lost (a trace stub
remains and the rebuild respects the loss), and a merged institution
is a transfer, not a loss. Flag off, nothing changes.
"""
import unittest

import extinction as ex
import history_base as hb
import history_loss as hl
import institution_archives as ia


def synthetic_world(loss_on=True):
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
                'hyp:01:1:1': {'status': 'held', 'form': 'f1'},
                'hyp:01:2:1': {'status': 'candidate', 'form': 'f2'},
                'hyp:01:3:1': {'status': 'dormant', 'form': 'f3'}}},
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
    hb.configure(w, True)
    if loss_on:
        hl.configure(w, True)
    return w


def swept_world(loss_on=True):
    w = synthetic_world(loss_on)
    ex.sweep(w)
    return w


class LossApplicationTests(unittest.TestCase):
    def test_dead_bearers_hypotheses_are_lost_and_traced(self):
        w = swept_world()
        appended = hl.apply(w)
        belief = [e for e in appended if e['kind'] == 'belief_lost']
        self.assertEqual({e['holder'] for e in belief}, {'01', '03'})
        lost01 = next(e for e in belief if e['holder'] == '01')
        self.assertEqual(lost01['count'], 3)
        self.assertEqual([h['id'] for h in lost01['hypotheses']],
                         ['hyp:01:1:1', 'hyp:01:2:1', 'hyp:01:3:1'])
        # The store no longer holds them; the living bearer is untouched.
        self.assertEqual(w['beliefs']['01']['hypotheses'], {})
        self.assertEqual(list(w['beliefs']['02']['hypotheses']),
                         ['hyp:02:1:1'])

    def test_dissolved_archive_is_lost_merged_is_not(self):
        w = swept_world()
        hl.apply(w)
        stub = ia.for_institution(w, 'a')
        self.assertTrue(stub['lost'])
        self.assertEqual(stub['history'], [])
        self.assertEqual(stub['motions'], [])
        self.assertEqual(stub['trace_counts'],
                         {'history': 2, 'motions': 1})
        merged = ia.for_institution(w, 'b')
        self.assertNotIn('lost', merged)
        self.assertEqual(len(merged['history']), 1)
        self.assertEqual(hl.lost_archive_ids(w), {'a'})

    def test_rebuild_does_not_resurrect_a_lost_archive(self):
        w = swept_world()
        hl.apply(w)
        ia.record(w)
        stub = ia.for_institution(w, 'a')
        self.assertTrue(stub['lost'])
        self.assertEqual(stub['motions'], [])

    def test_apply_is_idempotent(self):
        w = swept_world()
        first = hl.apply(w)
        self.assertTrue(first)
        self.assertEqual(hl.apply(w), [])
        self.assertEqual(len(w[hl.LOG_KEY]), len(first))

    def test_flag_off_changes_nothing(self):
        w = swept_world(loss_on=False)
        self.assertEqual(hl.apply(w), [])
        self.assertEqual(len(w['beliefs']['01']['hypotheses']), 3)
        archive = ia.for_institution(w, 'a')
        self.assertNotIn('lost', archive)
        self.assertEqual(len(archive['history']), 2)
        self.assertNotIn(hl.LOG_KEY, w)

    def test_extinction_counts_still_match_the_baseline_shape(self):
        # The P1b enumeration is untouched by the loss application:
        # loss counts derive from the same candidates it recorded.
        w = swept_world()
        appended = hl.apply(w)
        candidates = {e['holder']: e['belief_lost_candidates']
                      for e in w['extinction_log']
                      if e['holder_kind'] == 'person'}
        for e in appended:
            if e['kind'] == 'belief_lost':
                self.assertEqual(e['count'], candidates[e['holder']])


class ArchiveCapacityTests(unittest.TestCase):
    def test_capacity_sheds_oldest_history_then_motions(self):
        w = swept_world()
        hl.apply(w)
        hl.configure_capacity(w, 2)
        ia.record(w)
        entry = ia.for_institution(w, 'c')
        self.assertEqual(len(entry['history']) + len(entry['motions']), 0)
        big = {'version': 1, 'institution': 'x',
               'history': [{'period': p} for p in range(5)],
               'motions': [{'period': p} for p in range(3)]}
        trimmed = ia.apply_capacity(dict(big, history=list(big['history']),
                                         motions=list(big['motions'])), 4)
        self.assertEqual(len(trimmed['history']), 1)
        self.assertEqual(len(trimmed['motions']), 3)
        self.assertEqual(trimmed['history'][0]['period'], 4)
        self.assertEqual(trimmed['shed_counts'],
                         {'history': 4, 'motions': 0})
        trimmed2 = ia.apply_capacity(
            {'version': 1, 'institution': 'x',
             'history': [{'period': 1}],
             'motions': [{'period': p} for p in range(4)]}, 2)
        self.assertEqual(len(trimmed2['history']), 0)
        self.assertEqual(len(trimmed2['motions']), 2)
        self.assertEqual(trimmed2['shed_counts'],
                         {'history': 1, 'motions': 2})

    def test_no_capacity_key_leaves_record_unchanged(self):
        w = swept_world()
        hl.apply(w)
        ia.record(w)
        entry = ia.for_institution(w, 'a')
        self.assertNotIn('shed_counts', entry)


class ReactivationTests(unittest.TestCase):
    def test_probability_is_monotonic_in_trace_and_flat_is_not(self):
        w = swept_world()
        hl.configure_reactivation(w, scale=2.0)
        probs = [hl.reactivation_probability(w, t)
                 for t in (0, 1, 2, 5, 20)]
        self.assertEqual(probs[0], 0.0)
        self.assertTrue(all(a < b for a, b in zip(probs, probs[1:])))
        hl.configure_reactivation(w, flat_rate=0.25)
        flat = [hl.reactivation_probability(w, t) for t in (0, 1, 20)]
        self.assertEqual(flat, [0.25, 0.25, 0.25])

    def test_tiny_scale_reactivates_beliefs_and_archive(self):
        w = swept_world()
        hl.apply(w)
        hl.configure_reactivation(w, scale=0.001)
        w['period'] = 8
        appended = hl.reactivate(w)
        kinds = {(e['kind'], e['holder']) for e in appended}
        self.assertIn(('belief_reactivated', '01'), kinds)
        self.assertIn(('archive_reactivated', 'a'), kinds)
        self.assertEqual(len(w['beliefs']['01']['hypotheses']), 3)
        stub = ia.for_institution(w, 'a')
        self.assertNotIn('lost', stub)
        self.assertEqual(len(stub['history']), 2)
        ia.record(w)
        rebuilt = ia.for_institution(w, 'a')
        self.assertNotIn('lost', rebuilt)
        self.assertEqual(len(rebuilt['history']), 2)
        self.assertEqual(hl.reactivate(w), [])

    def test_huge_scale_reactivates_nothing(self):
        w = swept_world()
        hl.apply(w)
        hl.configure_reactivation(w, scale=1e18)
        w['period'] = 8
        self.assertEqual(hl.reactivate(w), [])
        self.assertEqual(w['beliefs']['01']['hypotheses'], {})

    def test_no_reactivation_without_parameters(self):
        w = swept_world()
        hl.apply(w)
        w['period'] = 8
        self.assertEqual(hl.reactivate(w), [])
        self.assertNotIn('history_reactivation_scale', w)

    def test_same_period_loss_is_not_trialled(self):
        w = swept_world()
        hl.apply(w)
        hl.configure_reactivation(w, scale=0.001)
        self.assertEqual(hl.reactivate(w), [])


if __name__ == '__main__':
    unittest.main()


class TransmittedBeliefTest(unittest.TestCase):
    def test_transmitted_hypotheses_are_not_lost(self):
        # Ledger #32 refinement (P5): a hypothesis the dead bearer
        # transmitted survives as the receiver's taught candidate and
        # is excluded from belief.lost; the rest are lost as before.
        w = synthetic_world()
        w['beliefs']['02']['hypotheses']['hyp:02:9:1'] = {
            'status': 'candidate', 'origin': 'taught',
            'taught_from': '01', 'source_hyp_id': 'hyp:01:1:1'}
        ex.sweep(w)
        records = hl.apply(w)
        lost = [r for r in records if r['kind'] == 'belief_lost'
                and r['holder'] == '01']
        self.assertEqual(len(lost), 1)
        self.assertEqual(lost[0]['count'], 2)
        self.assertEqual([h['id'] for h in lost[0]['hypotheses']],
                         ['hyp:01:2:1', 'hyp:01:3:1'])
        self.assertEqual(w['beliefs']['01']['hypotheses'], {})
