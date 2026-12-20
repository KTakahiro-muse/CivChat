"""P10 preregistration (advance preparation) tests: the judge's
indicator computation on synthetic worlds, including the drift
baseline comparison and the P6c / P7 outputs (included by the
2026-12-19 dependency judgment)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'tools'))

import p10_judge


def world(divergence=(0.1, 0.2, 0.4), population=(100, 110, 130, 160)):
    return {
        'population_history': list(population),
        'emotion_evolution': {'stats': {'divergence': [
            {'period': i + 1, 'value': v}
            for i, v in enumerate(divergence)]}},
        'institutions': {},
    }


class Indicators(unittest.TestCase):
    def test_i1_exceeds_baseline(self):
        treatment = world(divergence=(0.1, 0.5))
        baseline = world(divergence=(0.1, 0.2))
        out = p10_judge.compute_indicators(treatment, baseline)
        self.assertEqual(out['I1']['verdict'], 'exceeds_baseline')
        self.assertEqual(out['I1']['treatment_final_divergence'], 0.5)

    def test_i1_not_above_baseline(self):
        out = p10_judge.compute_indicators(world(divergence=(0.1, 0.2)),
                                           world(divergence=(0.1, 0.5)))
        self.assertEqual(out['I1']['verdict'], 'not_above_baseline')

    def test_i1_no_baseline(self):
        out = p10_judge.compute_indicators(world())
        self.assertEqual(out['I1']['verdict'], 'no_baseline')

    def test_i2_correlation_flag(self):
        out = p10_judge.compute_indicators(world())
        self.assertIsNotNone(out['I2']['pearson_r'])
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
        self.assertEqual(out['I4']['tool_adoptions'], 0)


if __name__ == '__main__':
    unittest.main()
