import unittest
from copy import deepcopy

import drift_conversion_analysis as analysis


def history(rates, distributed=None, balances=None):
    rows = []
    for i, rate in enumerate(rates):
        period = i + 1
        rows.append(dict(
            period=period, members=10, contributors=int(rate * 10),
            transfers=2,
            distributed=(distributed[i] if distributed else 0),
            balance=(balances[i] if balances else 100),
        ))
    return rows


class DriftConversionAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.w = {
            'quasi_parameter_history': {
                '4': {'ordinary_credit_term': 4},
                '5': {'ordinary_credit_term': 6},
            },
            'institutions': {
                'drift': dict(kind='mutual_aid', practice=None, formed=1,
                              history=history([.2] * 4 + [.8] * 4)),
                'conv': dict(kind='other', practice=None, formed=1,
                             history=history([.5] * 8,
                                             distributed=[10] * 4 + [0] * 4,
                                             balances=[100, 90, 80, 70, 80, 90, 100, 110])),
                'formal': dict(kind='mutual_aid', practice=None, formed=1,
                               history=history([.2] * 4 + [.8] * 4),
                               motions=[dict(field='dues', value=5, period=4,
                                             status='passed', resolved=5)]),
                'short': dict(kind='mutual_aid', practice=None, formed=1,
                              history=history([.2] * 3)),
            },
        }
        self.premises = {
            'environment': {
                'ordinary_credit_term': {'affects_kinds': ['mutual_aid']},
            },
            'thresholds': {'contribution_rate': 0.3},
            'conversion_indicators': ['activity_mode'],
        }

    def test_drift_candidate(self):
        result = analysis.report(self.w, self.premises)
        self.assertEqual(result['status'], 'candidates_only')
        drift = result['drift_candidates']
        self.assertEqual([row['institution'] for row in drift], ['drift'])
        row = drift[0]
        self.assertEqual(row['anchor'], 5)
        self.assertEqual(row['environment_changes'][0]['parameter'],
                         'ordinary_credit_term')
        self.assertIn('contribution_rate', row['shifted_metrics'])
        self.assertEqual(row['passed_motions_in_window'], [])

    def test_conversion_candidate(self):
        result = analysis.report(self.w, self.premises)
        conv = result['conversion_candidates']
        self.assertEqual([row['institution'] for row in conv], ['conv'])
        self.assertEqual(conv[0]['changed_indicators'], ['activity_mode'])
        self.assertEqual(conv[0]['environment_changes'], [])

    def test_passed_motion_excludes(self):
        result = analysis.report(self.w, self.premises)
        for label in ('drift_candidates', 'conversion_candidates',
                      'ambiguous', 'unexplained_shift'):
            self.assertNotIn('formal', [row['institution'] for row in result[label]])
            self.assertNotIn('short', [row['institution'] for row in result[label]])

    def test_no_premises_no_candidates(self):
        result = analysis.report(self.w, {})
        for label in ('drift_candidates', 'conversion_candidates',
                      'ambiguous', 'unexplained_shift'):
            self.assertEqual(result[label], [])

    def test_report_is_read_only(self):
        original_world = deepcopy(self.w)
        original_premises = deepcopy(self.premises)
        result = analysis.report(self.w, self.premises)
        result['drift_candidates'][0]['shifted_metrics'].clear()
        result['premises']['thresholds'].clear()
        self.assertEqual(self.w, original_world)
        self.assertEqual(self.premises, original_premises)


if __name__ == '__main__':
    unittest.main()
