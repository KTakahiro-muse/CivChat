"""Large-review group 2, fingerprint pointers 140-143 (the part
that does not touch law_id.py): Q6 settings and emotion-trait
connection conditions are collected, a progression-stable
conditions digest exists, and digest failure is distinct from
absence."""
import unittest
from copy import deepcopy

import observation_metrics as om
from test_observation_metrics import fixture


def conditions(w):
    return om.snapshot(w)['experiment_conditions']


class FingerprintReviewG2(unittest.TestCase):
    def test_q6_law_id_settings_are_collected(self):
        # 140: read-only collection of the world's law_id record.
        w = fixture()
        w['law_id'] = {'internal': True, 'noprof': True}
        cond = conditions(w)
        self.assertEqual(cond['interventions']['law_id'],
                         {'internal': True, 'noprof': True})
        other = fixture()
        other['law_id'] = {'notrade': True}
        self.assertNotEqual(cond['conditions_digest'],
                            conditions(other)['conditions_digest'])
        self.assertIsNone(conditions(fixture())
                          ['interventions']['law_id'])

    def test_emotion_connection_conditions_are_collected(self):
        # 141
        w = fixture()
        w['emotion_transmission_shuffle'] = True
        w['emotion_m1_readout'] = True
        w['emotion_evolution'] = {'params': {'transmission_rate': 0.3}}
        top = conditions(w)['background']['top_level_conditions']
        self.assertEqual(top['emotion_transmission_shuffle'], True)
        self.assertEqual(top['emotion_m1_readout'], True)
        self.assertIsNone(top['emotion_m2_readout'])
        self.assertEqual(top['emotion_params'],
                         {'transmission_rate': 0.3})
        changed = fixture()
        changed['emotion_m2_readout'] = True
        self.assertNotEqual(conditions(w)['conditions_digest'],
                            conditions(changed)['conditions_digest'])

    def test_conditions_digest_is_stable_under_progression(self):
        # 142: period, event_seq, vocabulary growth and RNG state
        # all move as a run progresses; the conditions digest
        # must not.
        w = fixture()
        before = conditions(w)
        progressed = fixture()
        progressed['period'] = 40
        progressed['event_seq'] = 9999
        progressed['rng'] = {'state': [7, 8, 9]}
        progressed['rng_streams'] = {'a': {'state': [1]}, 'b': {}}
        progressed['annual_counts'] = {
            '1': {'sale': 3}, '9': {'new_kind': 1}}
        after = conditions(progressed)
        self.assertNotEqual(before['digest'], after['digest'])
        self.assertEqual(before['conditions_digest'],
                         after['conditions_digest'])

    def test_digest_failure_is_distinct_from_absence(self):
        # 143
        w = fixture()
        w['rng'] = object()  # present, but not digestible
        cond = conditions(w)
        self.assertTrue(str(cond['rng_streams']['rng_digest'])
                        .startswith('digest-error:'))
        missing = fixture()
        del missing['rng']
        self.assertIsNone(conditions(missing)
                          ['rng_streams']['rng_digest'])


if __name__ == '__main__':
    unittest.main()
