import copy
import random
import unittest

import engine
import quasi_parameters as qp
import world_laws


class QuasiParameters(unittest.TestCase):
    def setUp(self):
        self.w = engine.init(1, 100)

    def test_world_laws(self):
        w = self.w
        laws = world_laws.configure(w, 'fixed:80')
        qp.record(w)
        self.assertEqual(w['quasi_parameter_history'], {
            str(w['period'] + 1): {
                'mortality_law': laws['mortality'],
                'credit_response': False,
            },
        })

    def test_optional_parameters(self):
        w = self.w
        w['ordinary_credit_term'] = 8
        qp.record(w)
        del w['ordinary_credit_term']
        w['period'] += 1
        w['innovation_timing'] = None
        qp.record(w)
        self.assertEqual(w['quasi_parameter_history'], {
            '1': {'ordinary_credit_term': 8},
            '2': {'innovation_timing': None},
        })

    def test_no_parameters(self):
        qp.record(self.w)
        self.assertNotIn('quasi_parameter_history', self.w)
        self.assertEqual(qp.history(self.w, 'mortality_law'), [])

    def test_missing_nested_keys(self):
        self.w['world_laws'] = {}
        self.assertIs(qp.read_value(self.w, qp.REGISTRY[0]), qp.MISSING)
        qp.record(self.w)
        self.assertNotIn('quasi_parameter_history', self.w)

    def test_copies(self):
        w = self.w
        laws = world_laws.configure(w, 'fixed:80')
        qp.record(w)
        laws['mortality']['age'] = 90
        w['period'] += 1
        qp.record(w)

        qp.history(w, 'mortality_law')[0][1]['age'] = 100
        _, old, new = qp.changes(w, 'mortality_law')[0]
        old['age'] = new['age'] = 110
        self.assertEqual(qp.history(w, 'mortality_law'), [
            (1, {'type': 'fixed', 'age': 80}),
            (2, {'type': 'fixed', 'age': 90}),
        ])

    def test_world_and_rng_state(self):
        w = self.w
        world_laws.configure(w, 'ordinary')
        engine.stream_key(w, 'test')
        before = copy.deepcopy(w)
        random_state = random.getstate()
        qp.record(w)
        self.assertEqual(random.getstate(), random_state)
        w.pop('quasi_parameter_history')
        self.assertEqual(w['rng_streams'], before['rng_streams'])
        self.assertEqual(w, before)

    def test_history_and_changes(self):
        w = self.w
        for period, term in [(0, 8), (1, 8), (2, 12), (9, 12)]:
            w.update(period=period, ordinary_credit_term=term)
            qp.record(w)
        rows = w['quasi_parameter_history']
        w['quasi_parameter_history'] = dict(reversed(list(rows.items())))
        self.assertEqual(qp.history(w, 'ordinary_credit_term'), [(1, 8), (2, 8), (3, 12), (10, 12)])
        self.assertEqual(qp.changes(w, 'ordinary_credit_term'), [(3, 8, 12)])
        self.assertEqual(qp.history(w, 'unknown'), [])

    def test_engine_period_end(self):
        w = self.w
        world_laws.configure(w, 'ordinary', credit_response=True)
        for season in range(1, 4):
            engine.step(w)
            self.assertEqual(w['period'], season)
            self.assertEqual(set(w['quasi_parameter_history']), {str(i) for i in range(1, season + 1)})
        self.assertEqual(qp.history(w, 'credit_response'), [(1, True), (2, True), (3, True)])
