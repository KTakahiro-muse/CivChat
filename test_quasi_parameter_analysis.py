import unittest
from copy import deepcopy

import quasi_parameter_analysis as analysis


class QuasiParameterAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.w = {
            'quasi_parameter_history': {
                '10': {'innovation_timing': {'delay': 2}},
                '3': {'ordinary_credit_term': 6, 'credit_response': False},
                '1': {'ordinary_credit_term': 4, 'credit_response': True,
                      'innovation_timing': {'delay': 1}},
            },
            'institutions': {
                'later': dict(kind='mutual_aid', formed=7),
                'boundary': dict(kind='mutual_aid', formed=2, closed=3,
                                 status='closed', close_reason='expired'),
                'active': dict(kind='mutual_aid', practice='loans', formed=2, closed=7),
                'outside': dict(kind='mutual_aid', formed=8),
                'other': dict(kind='other', practice='loans', formed=3, closed=4),
            },
        }
        self.premises = {
            'ordinary_credit_term': dict(affects_kinds=['mutual_aid'], widen_when='increase'),
            'credit_response': dict(affects_practices=['loans'], widen_when='true'),
        }

    def test_change_points(self):
        self.assertEqual(analysis.change_points(self.w), [
            dict(period=3, parameter='credit_response', old=True, new=False),
            dict(period=3, parameter='ordinary_credit_term', old=4, new=6),
            dict(period=10, parameter='innovation_timing', old={'delay': 1}, new={'delay': 2}),
        ])

    def test_institution_spans(self):
        spans = analysis.institution_spans(self.w)
        self.assertEqual([s['id'] for s in spans],
                         ['active', 'boundary', 'other', 'later', 'outside'])
        self.assertEqual(spans[1], dict(id='boundary', kind='mutual_aid', practice=None,
                                        formed=2, closed=3, status='closed',
                                        close_reason='expired'))
        self.assertEqual(spans[3], dict(id='later', kind='mutual_aid', practice=None,
                                        formed=7, closed=None, status='active',
                                        close_reason=None))

    def test_direction_of(self):
        for old, new, premise, expected in [
            (1, 2.5, 'decrease', 'increase'),
            (2, 1, 'increase', 'decrease'),
            (2, 2.0, 'increase', None),
            (False, 2, 'increase', None),
            ({}, {'delay': 1}, 'decrease', None),
            (True, False, 'true', 'false'),
            (False, True, 'false', 'true'),
            (True, True, 'true', 'true'),
            (1, False, 'false', None),
        ]:
            with self.subTest(old=old, new=new, premise=premise):
                self.assertEqual(analysis.direction_of(old, new, premise), expected)

    def test_correspondence(self):
        boolean, numeric = analysis.correspondence(self.w, self.premises)
        self.assertEqual(numeric, dict(
            period=3, parameter='ordinary_credit_term', old=4, new=6,
            effect='widened', premise=self.premises['ordinary_credit_term'],
            active_at_change=['active', 'boundary'], formed_after=['later'],
            closed_after=['active'],
        ))
        self.assertEqual(boolean['parameter'], 'credit_response')
        self.assertEqual(boolean['effect'], 'narrowed')
        self.assertEqual(boolean['active_at_change'], ['active', 'other'])
        self.assertEqual(boolean['closed_after'], ['active', 'other'])

    def test_report_is_read_only(self):
        original_world = deepcopy(self.w)
        original_premises = deepcopy(self.premises)
        result = analysis.report(self.w, self.premises, window=2)
        self.assertEqual(result['premises'], original_premises)
        self.assertEqual(result['window'], 2)
        numeric = result['correspondence'][1]
        self.assertEqual(numeric['formed_after'], [])
        self.assertEqual(numeric['closed_after'], [])
        numeric['premise']['affects_kinds'].clear()
        self.assertEqual(result['premises'], original_premises)
        result['premises']['credit_response']['affects_practices'].clear()
        result['change_points'][-1]['new']['delay'] = 9
        self.assertEqual(self.w, original_world)
        self.assertEqual(self.premises, original_premises)


if __name__ == '__main__':
    unittest.main()
