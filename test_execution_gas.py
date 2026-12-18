"""N13 (execution cost as in-world gas) tests.

Acceptance (plan section 1.7, unit N13): at influence zero the
conventional behaviour is reproduced exactly (no hours drawn, no
archive consumption); at raised influence, the running cost of
complex procedures is recorded as in-world resource consumption.
Metering counts only this period's actually performed basic
operations. The machine-side budget cap truncates metering without
stopping the world. Parameter changes leave an intervention trace.
Flag-off equality is checked via tools/flag_baseline (new
'execution_gas' configuration).
"""
import random
import unittest

import engine as e
import execution_gas as gas
import institutions as inst
import quasi_parameters
import structural_evolution as se


def fake_rng(w, key):
    return random.Random(f"{w['seed']}:{key}")


class FakeLog:
    def __call__(self, w, kind, **kw):
        return {'id': 1, 'period': w['period'] + 1, 'kind': kind}


class Api:
    def live(self, actor):
        return actor.get('alive', True)

    def log(self, *args, **kwargs):
        pass


def make_world(influence=0.0, op_cap=None):
    w = e.init(42, 44)
    w['social_dynamics_version'] = 1
    se.configure(w)
    gas.configure(w, True, influence, op_cap)
    e.begin(w)
    inst.found(w, '01', 'a', dict(op='organize', kind='mutual_aid',
                                  dues_cents=10), e.log)
    g = w['institutions']['a']
    g['members'] = ['01', '02']
    for actor in ('01', '02'):
        w['actors'][actor]['hours'] = 10
    w['period'] = 20
    period = w['period'] + 1
    g['motions'] = [
        {'period': period, 'field': 'dues', 'actor': '01',
         'status': 'pending'},
        {'period': period, 'field': 'dues', 'actor': '02',
         'status': 'pending'},
        {'period': period - 1, 'field': 'dues', 'actor': '01',
         'status': 'passed'}]
    return w, g


class Metering(unittest.TestCase):
    def test_counts_only_current_period_operations(self):
        w, _g = make_world()
        out = gas.meter_period(w, fake_rng, FakeLog(), Api())
        row = out['meters'][0]
        self.assertEqual(row['counts']['motion'], 2)
        self.assertEqual(row['operations'], 2)

    def test_zero_influence_charges_nothing(self):
        w, _g = make_world(influence=0.0)
        gas.meter_period(w, fake_rng, FakeLog(), Api())
        self.assertEqual(w['actors']['01']['hours'], 10)
        self.assertEqual(w['actors']['02']['hours'], 10)
        budget = w['execution_gas']['budgets']['a']
        self.assertEqual(budget['time_spent'], 0.0)
        self.assertEqual(budget['archive_used'], 0)

    def test_raised_influence_consumes_time(self):
        w, _g = make_world(influence=1.0)
        out = gas.meter_period(w, fake_rng, FakeLog(), Api())
        row = out['meters'][0]
        self.assertEqual(row['gas'], 2.0)
        self.assertEqual(row['charged_hours'], 2)
        total = w['actors']['01']['hours'] + w['actors']['02']['hours']
        self.assertEqual(total, 18)
        budget = w['execution_gas']['budgets']['a']
        self.assertEqual(budget['time_spent'], 2.0)

    def test_op_cap_truncates_metering_not_the_world(self):
        w, _g = make_world(influence=1.0, op_cap=1)
        out = gas.meter_period(w, fake_rng, FakeLog(), Api())
        row = out['meters'][0]
        self.assertTrue(row['budget_exceeded'])
        self.assertEqual(row['operations'], 1)


class ParameterTrace(unittest.TestCase):
    def test_change_leaves_trace_and_registers_as_quasi_parameter(self):
        w, _g = make_world()
        gas.configure(w, True, 0.5)
        history = w['execution_gas']['param_history']
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]['before']['influence'], 0.0)
        self.assertEqual(history[0]['after']['influence'], 0.5)
        quasi_parameters.record(w)
        row = w['quasi_parameter_history'][str(w['period'] + 1)]
        self.assertEqual(row['execution_gas_influence'], 0.5)


class FlagOff(unittest.TestCase):
    def test_inert(self):
        w = e.init(42, 44)
        self.assertEqual(gas.season_end(w, fake_rng, FakeLog(), Api()), {})
        self.assertNotIn('execution_gas', w)


if __name__ == '__main__':
    unittest.main()
