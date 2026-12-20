"""P10 preregistration (advance preparation) tests: the judge's
indicator computation on synthetic worlds, including the drift
baseline comparison and the P6c / P7 outputs (included by the
2026-12-19 dependency judgment)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'tools'))

import p10_judge


PARAMS = {'copy_error_rate': 0.05, 'transmission_rate': 0.3,
          'hybrid_rate': 0.1}


def world(divergence=(0.1, 0.2, 0.4), population=(100, 110, 130, 160),
          baseline=False):
    w = {
        'seed': 7,
        'population_history': list(population),
        'emotion_evolution': {'params': dict(PARAMS),
                              'stats': {'divergence': [
                                  {'period': i + 1, 'value': v}
                                  for i, v in enumerate(divergence)]}},
        'institutions': {},
    }
    if baseline:
        w['emotion_transmission_shuffle'] = True
    return w


class Indicators(unittest.TestCase):
    def test_i1_exceeds_baseline(self):
        treatment = world(divergence=(0.1, 0.5))
        baseline = world(divergence=(0.1, 0.2), baseline=True)
        out = p10_judge.compute_indicators(treatment, baseline)
        self.assertEqual(out['I1']['verdict'], 'exceeds_baseline')
        self.assertEqual(out['I1']['treatment_final_divergence'], 0.5)
        self.assertEqual(out['I1']['eligibility'], [])

    def test_i1_not_above_baseline(self):
        out = p10_judge.compute_indicators(
            world(divergence=(0.1, 0.2)),
            world(divergence=(0.1, 0.5), baseline=True))
        self.assertEqual(out['I1']['verdict'], 'not_above_baseline')

    def test_i1_no_baseline(self):
        out = p10_judge.compute_indicators(world())
        self.assertEqual(out['I1']['verdict'], 'no_baseline')

    def test_i1_ineligible_baseline(self):
        treatment = world(divergence=(0.1, 0.2, 0.4))
        stopped_early = world(divergence=(0.1, 0.2), baseline=True)
        out = p10_judge.compute_indicators(treatment, stopped_early)
        self.assertEqual(out['I1']['verdict'], 'ineligible_baseline')
        self.assertTrue(any('periods' in problem
                            for problem in out['I1']['eligibility']))
        unshuffled = world(divergence=(0.1, 0.2, 0.4))
        out = p10_judge.compute_indicators(treatment, unshuffled)
        self.assertEqual(out['I1']['verdict'], 'ineligible_baseline')
        self.assertTrue(any('shuffle' in problem
                            for problem in out['I1']['eligibility']))
        different_rates = world(divergence=(0.1, 0.2, 0.4), baseline=True)
        different_rates['emotion_evolution']['params'][
            'transmission_rate'] = 0.2
        out = p10_judge.compute_indicators(treatment, different_rates)
        self.assertEqual(out['I1']['verdict'], 'ineligible_baseline')
        self.assertTrue(any('parameters' in problem
                            for problem in out['I1']['eligibility']))

    def test_i1_not_computable_final(self):
        treatment = world(divergence=(0.1, None))
        baseline = world(divergence=(0.1, 0.2), baseline=True)
        out = p10_judge.compute_indicators(treatment, baseline)
        self.assertEqual(out['I1']['verdict'], 'not_computable')
        self.assertIsNone(out['I1']['treatment_final_divergence'])

    def test_i2_correlation_flag(self):
        out = p10_judge.compute_indicators(world())
        self.assertIsNotNone(out['I2']['pearson_r'])
        self.assertEqual(out['I2']['flag'], 'associated')

    def test_i2_not_computable_flag(self):
        out = p10_judge.compute_indicators(world(divergence=(0.1, 0.2)))
        self.assertIsNone(out['I2']['pearson_r'])
        self.assertEqual(out['I2']['flag'], 'not_computable')

    def test_i2_pairs_by_period_across_gaps(self):
        w = world()
        w['emotion_evolution']['stats']['divergence'] = [
            {'period': 1, 'value': 0.1},
            {'period': 2, 'value': None},
            {'period': 3, 'value': 0.4},
            {'period': 4, 'value': 0.8},
        ]
        w['population_history'] = [100, 999, 130, 160]
        out = p10_judge.compute_indicators(w)
        # Period 2 is out (no value); the rest pair with the
        # population of their own period, not their position.
        self.assertEqual(out['I2']['paired_periods'], 3)
        self.assertEqual(out['I2']['flag'], 'associated')

    def test_i3_breakdown_and_half_life(self):
        w = world()
        w['dissonance'] = {'events': [
            {'status': 'closed', 'resolution': 'exit',
             'period_first': 1, 'period_last': 3},
            {'status': 'open', 'resolution': None,
             'period_first': 2, 'period_last': 2}], 'open': {}}
        out = p10_judge.compute_indicators(w)
        self.assertEqual(out['I3']['breakdown']['exit'], 1)
        self.assertEqual(out['I3']['half_life'], 3)

    def test_i4_adoptions_and_enforcements(self):
        w = world()
        w['institutions'] = {'a': {'stances': {'tool': {'versions': [
            {'action': 'adopt'}, {'action': 'repeal'},
            {'action': 'adopt'}]}}}}
        w['constraint_tools'] = {'enforcements': [1, 2], 'cases': [1]}
        out = p10_judge.compute_indicators(w)
        self.assertEqual(out['I4']['tool_adoptions'], 2)
        self.assertEqual(out['I4']['enforcements'], 2)

    def test_premise_counts_ride_along(self):
        w = world()
        w['constraint_tools'] = {'enforcements': [], 'cases': []}
        w['institutions'] = {
            'a': {'motions': [{'field': 'stance'}, {'field': 'dues'},
                              {'field': 'stance'}],
                  'stances': {'hypothesis': {'versions': [
                      {'action': 'adopt'}]}}},
            'b': {'motions': [{'field': 'stance'}],
                  'stances': {'tool': {'versions': [
                      {'action': 'adopt'}, {'action': 'repeal'}]}}},
        }
        out = p10_judge.compute_indicators(w)
        self.assertEqual(out['I4']['premise'],
                         {'stance_motions': 3,
                          'institutions_with_current_stance': 1})

    def test_missing_layers_report_none(self):
        out = p10_judge.compute_indicators({'institutions': {}})
        self.assertIsNone(out['I1'])
        self.assertIsNone(out['I3'])
        # The preregistration prescribes None for a missing layer:
        # a world without constraint tools has no I4, not an I4 of
        # zeros (which would read as a layer that ran and produced
        # nothing).
        self.assertIsNone(out['I4'])


if __name__ == '__main__':
    unittest.main()
