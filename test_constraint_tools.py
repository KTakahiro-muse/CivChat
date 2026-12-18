"""P7 (constraint tools, the F instruments) tests.

Acceptance (plan section 1.6, unit P7): the physical boundary check
works (contents outside the closed catalog schema are rejected at
adoption); a forced harness runs adopt -> enforce -> repeal for an
automatic tool (F1) with money actually moving and both attribution
references present; the discretionary tool (F2) opens cases, the
enforcer's decision is recorded with both parties, and a declined
case does not reopen. Whether tools get adopted in free runs is
observation only. Flag-off equality is checked via
tools/flag_baseline (new 'constraint_tools' configuration).
"""
import random
import unittest

import constraint_tools as ct
import dissonance as dis
import engine as e
import governance as gov
import institutions as inst
import learning
import learning_mining as lm
import stances
import structural_evolution as se

DOMAIN = lm.DOMAIN_KEY
FEE = dict(action='adopt', type='tool',
           content={'tool': 'motion_fee', 'params': {'amount': 50}})
CYCLE = dict(action='adopt', type='tool',
             content={'tool': 'review_cycle', 'params': {'seasons': 2}})
FINE = dict(action='adopt', type='tool',
            content={'tool': 'dissonance_fine', 'params': {'amount': 100},
                     'enforcer': '01'})
REPEAL_TOOL = dict(action='repeal', type='tool')
HYP = dict(action='adopt', type='hypothesis',
           content={'hypothesis': 'yield-follows-observed',
                    'form': [1, -1], 'domain_key': DOMAIN,
                    'evidence_refs': ['ev-1']})


def fake_rng(w, key):
    return random.Random(f"{w['seed']}:{key}")


class FakeLog:
    def __call__(self, w, kind, **kw):
        return {'id': 1, 'period': w['period'] + 1, 'kind': kind}


class FixedRng:
    def random(self):
        return 0.0


class MoneyApi:
    def live(self, actor):
        return actor.get('alive', True)

    def amount(self, w, k):
        return w['money'].get(k, 0)

    def pay(self, w, a, b, n, reason):
        if self.amount(w, a) < n:
            return False
        w['money'][a] -= n
        w['money'][b] = w['money'].get(b, 0) + n
        return True

    def rng(self, w, key):
        return FixedRng()

    def log(self, *args, **kwargs):
        pass


def make_world(tools=True, dissonance_on=False):
    w = e.init(42, 44)
    w['social_dynamics_version'] = 1
    se.configure(w)
    stances.configure(w, True)
    if dissonance_on:
        learning.configure(w, True)
        dis.configure(w, True)
    if tools:
        ct.configure(w, True)
    e.begin(w)
    inst.found(w, '01', 'a', dict(op='organize', kind='mutual_aid',
                                  dues_cents=10), e.log)
    g = w['institutions']['a']
    g['members'] = ['01', '02', '03']
    g['history'] = [dict(period=1, contributors=3, transfers=0,
                         distributed=0, balance=0)]
    w['period'] = 50
    for actor in ('01', '02', '03'):
        w['money'][actor] = 100000
    return w, g


def adopt(w, g, api, value):
    assert gov.propose(w, api, '01', 'a', 'stance', value, 'ordinary:test')
    w['period'] += 1
    gov.vote(w, api, 'a', g)
    assert g['motions'][-1]['status'] == 'passed'


class Boundary(unittest.TestCase):
    def test_catalog_is_closed(self):
        self.assertTrue(ct.validate_tool(FEE['content']))
        self.assertTrue(ct.validate_tool(CYCLE['content']))
        self.assertTrue(ct.validate_tool(FINE['content']))
        self.assertFalse(ct.validate_tool(
            {'tool': 'world_law_change', 'params': {}}))
        self.assertFalse(ct.validate_tool(
            {'tool': 'motion_fee', 'params': {'amount': 50, 'extra': 1}}))
        self.assertFalse(ct.validate_tool(
            {'tool': 'motion_fee', 'params': {'amount': 0}}))
        self.assertFalse(ct.validate_tool(
            {'tool': 'motion_fee', 'params': {'amount': 50},
             'world_law': 'gravity'}))
        self.assertFalse(ct.validate_tool(
            {'tool': 'dissonance_fine', 'params': {'amount': 100}}))
        self.assertFalse(ct.validate_tool(
            {'tool': 'motion_fee', 'params': {'amount': 50},
             'enforcer': '01'}))


class AutomaticFee(unittest.TestCase):
    def test_adopt_enforce_repeal_cycle(self):
        w, g = make_world()
        api = MoneyApi()
        adopt(w, g, api, FEE)
        account = g['account']
        before = w['money'][account]
        # A fresh motion this period is charged automatically.
        assert gov.propose(w, api, '02', 'a', 'dues', 20, 'ordinary:test')
        out = ct.season_end(w, fake_rng, FakeLog(), api)
        self.assertEqual(out['enforcements'], 1)
        self.assertEqual(w['money']['02'], 100000 - 50)
        self.assertEqual(w['money'][account], before + 50)
        record = w['constraint_tools']['enforcements'][-1]
        self.assertEqual(record['precedent_ref'], 'stance:a:1')
        self.assertTrue(record['cause_ref'].startswith('motion:a:'))
        self.assertEqual(record['outcome'], 'charged')
        # After repeal the chain stops.
        adopt(w, g, api, REPEAL_TOOL)
        w['period'] += 1
        assert gov.propose(w, api, '02', 'a', 'dues', 30, 'ordinary:test')
        out = ct.season_end(w, fake_rng, FakeLog(), api)
        self.assertEqual(out['enforcements'], 0)
        self.assertEqual(w['money']['02'], 100000 - 50)

    def test_unpaid_fee_is_recorded(self):
        w, g = make_world()
        api = MoneyApi()
        adopt(w, g, api, FEE)
        w['money']['02'] = 10
        assert gov.propose(w, api, '02', 'a', 'dues', 20, 'ordinary:test')
        ct.season_end(w, fake_rng, FakeLog(), api)
        record = w['constraint_tools']['enforcements'][-1]
        self.assertEqual(record['outcome'], 'unpaid')


class ReviewCycle(unittest.TestCase):
    def test_cycle_proposes_repeal_after_term(self):
        w, g = make_world()
        api = MoneyApi()
        adopt(w, g, api, CYCLE)
        stance = ct.current_tool(w, g)
        w['period'] = stance['period']
        ct.season_end(w, fake_rng, FakeLog(), api)
        self.assertFalse(any(m['origin'] == 'tool:review_cycle'
                             for m in g['motions']))
        w['period'] = stance['period'] + 1
        ct.season_end(w, fake_rng, FakeLog(), api)
        self.assertTrue(any(m['origin'] == 'tool:review_cycle'
                            for m in g['motions']))


class DiscretionaryFine(unittest.TestCase):
    def _world_with_dissonance(self):
        w, g = make_world(dissonance_on=True)
        api = MoneyApi()
        adopt(w, g, api, HYP)
        store = learning.get_store(w, '02', 'person', fake_rng)
        key = learning.dkey(DOMAIN)
        store['hypotheses']['h1'] = {
            'form': [0, 1], 'domain_key': key, 'status': 'active',
            'prospective_trials': 0, 'prospective_hits': 0}
        store['active'][key] = 'h1'
        stats = learning.new_stats(w['period'])
        for i in range(6):
            learning.stats_add(stats, 2.0, 2.0, 1.0, w['period'], 8,
                               event_id=f'ev-{i}')
        store['calib'][key] = stats
        opened, _ = dis.sweep(w, fake_rng, FakeLog(), api)
        assert len(opened) == 1
        return w, g, api

    def test_enforced_case_records_both_parties(self):
        w, g, api = self._world_with_dissonance()
        adopt(w, g, api, FINE)
        ct.season_end(w, fake_rng, FakeLog(), api)
        cases = w['constraint_tools']['cases']
        self.assertEqual(len(cases), 1)
        case = cases[0]
        self.assertEqual(case['decision'], 'enforced')
        self.assertEqual(case['target'], '02')
        self.assertEqual(case['enforcer'], '01')
        self.assertEqual(case['cause_ref'], 'dissonance:1')
        self.assertEqual(case['cost_paid'], 10)
        self.assertEqual(w['money']['02'], 100000 - 100)
        self.assertEqual(w['money']['01'], 100000 - 10)

    def test_declined_case_does_not_reopen(self):
        w, g, api = self._world_with_dissonance()
        w['money']['01'] = 0
        adopt(w, g, api, FINE)
        ct.season_end(w, fake_rng, FakeLog(), api)
        cases = w['constraint_tools']['cases']
        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0]['decision'], 'declined')
        self.assertEqual(w['money']['02'], 100000)
        ct.season_end(w, fake_rng, FakeLog(), api)
        self.assertEqual(len(w['constraint_tools']['cases']), 1)


class FlagOff(unittest.TestCase):
    def test_inert(self):
        w = e.init(42, 44)
        self.assertEqual(ct.season_end(w, fake_rng, FakeLog(), MoneyApi()),
                         {})
        self.assertNotIn('constraint_tools', w)


if __name__ == '__main__':
    unittest.main()
