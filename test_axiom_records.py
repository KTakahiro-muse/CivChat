"""C-0 axiom additional records (axiom_record_version=2) tests.

Design: CivChat_公理検査_C-0_追加記録の設計_2026-12-24.md sections
3-6 and the B05 yearly snapshot (B-3 report section 3.4). The layer
is observation only: the last test class pins that enabling it does
not change the trajectory of a small world.
"""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'tools'))

import axiom_records
import contracts
import governance
import institutions
import media
import econ_base
import engine
import n9a_axes
import stances


def world():
    w = {'period': 0, 'phase': 'ready', 'actors': {}, 'objects': {},
         'money': {}, 'ties': {}, 'event_seq': 0, 'event_counts': {},
         'annual_counts': {}, 'events': [],
         'config': {'log_mode': 'full'}}
    axiom_records.configure(w, True)
    return w


class ChoiceAggregates(unittest.TestCase):
    def test_pairs_presented_and_regret(self):
        w = world()
        axiom_records.record_choice(w, 'a', 'purchase', [
            {'key': 'equipment', 'feasible': True, 'evaluation': 10,
             'price_cents': 100},
            {'key': 'publication', 'feasible': True, 'evaluation': 50,
             'price_cents': 80},
            {'key': 'club_material', 'feasible': False,
             'evaluation': -5, 'price_cents': 10,
             'infeasible_category': 'unaffordable'},
        ], 'equipment')
        state = w['axiom_records']
        self.assertEqual(
            state['choice_pairs']['a|purchase|equipment|publication'],
            [1, 0, 0])
        presented = state['choice_presented'][
            'a|purchase|equipment|publication']
        self.assertEqual(presented, [1, 1, 0, 0, 0])
        # regret = best feasible evaluation (50) - chosen (10)
        self.assertEqual(state['choice_regret']['a|purchase'],
                         [1, 0, 40, 40, 1])
        self.assertEqual(state['choice_rules']['purchase'],
                         'uniform_random')

    def test_no_choice_deferred_only_counts_feasible(self):
        w = world()
        axiom_records.record_choice(w, 'a', 'life_goal', [
            {'key': 'security', 'feasible': True, 'evaluation': 1},
            {'key': 'rest', 'feasible': True, 'evaluation': 2},
        ], None, none_category='deferred')
        state = w['axiom_records']
        self.assertEqual(
            state['choice_none']['a|life_goal|deferred|rest,security'],
            1)
        presented = state['choice_presented'][
            'a|life_goal|rest|security']
        self.assertEqual(presented, [1, 0, 0, 0, 1])

    def test_activity_aggregation_per_period(self):
        w = world()
        w['phase'] = 'running'
        axiom_records.record_activity_attempt(
            w, 'a', 'work', True, True, 0.9, 10)
        axiom_records.record_activity_attempt(
            w, 'a', 'learn', False, True, 0.5, 10)
        axiom_records.record_activity_attempt(
            w, 'a', 'trade', False, False, 0.5, 10, 'unaffordable')
        axiom_records.flush_activity(w)
        state = w['axiom_records']
        self.assertIn('a|activity|work|learn', state['choice_pairs'])
        self.assertEqual(state['choice_regret']['a|activity'][0], 1)
        self.assertEqual(state['pending_activity'], {})

    def test_disabled_records_nothing(self):
        w = {'period': 0, 'phase': 'ready'}
        axiom_records.record_choice(w, 'a', 'purchase', [
            {'key': 'x', 'feasible': True, 'evaluation': 1},
            {'key': 'y', 'feasible': True, 'evaluation': 2}], 'x')
        self.assertNotIn('axiom_records', w)


class ContractOffers(unittest.TestCase):
    def make_world(self):
        w = world()
        w['actors'] = {
            'a': {'alive': True, 'location': 's', 'known_objects': []},
            'b': {'alive': True, 'location': 's', 'known_objects': []},
        }
        w['objects'] = {'O1': {'id': 'O1', 'kind': 'equipment',
                               'owner': 'a', 'units': 2, 'price': 500}}
        w['ties'] = {'b:a': {'trust': 0.9}}
        w['money'] = {'a': 10000, 'b': 0}
        return w

    def test_accepted_and_infeasible_offers(self):
        w = self.make_world()
        self.assertTrue(contracts.issue(
            w, engine, 'a', 'b', 'O1', 'credit_sale', term=4))
        self.assertFalse(contracts.issue(
            w, engine, 'a', 'b', 'O1', 'credit_sale', term=4))
        offers = w['axiom_records']['contract_offers']
        self.assertEqual(offers['credit_sale|4|accepted'], [1, 500])
        self.assertEqual(
            offers['credit_sale|4|infeasible_other'], [1, 0])
        by_actor = w['axiom_records']['contract_offers_by_actor']
        self.assertEqual(
            by_actor['a|lender|credit_sale|4|accepted'], [1, 500])
        self.assertEqual(
            by_actor['b|borrower|credit_sale|4|accepted'], [1, 500])

    def test_cash_loan_offer(self):
        w = self.make_world()
        self.assertTrue(contracts.cash_loan(
            w, engine, 'a', 'b', 300, term=2))
        offers = w['axiom_records']['contract_offers']
        self.assertEqual(offers['cash_loan|2|accepted'], [1, 300])


class HoldingChanges(unittest.TestCase):
    def test_replay_reproduces_final_holdings(self):
        w = world()
        w['actors'] = {
            'a': {'inventory': {}, 'known_objects': ['O1']},
            'b': {'inventory': {}, 'known_objects': []},
        }
        w['objects'] = {'O1': {'id': 'O1', 'kind': 'equipment',
                               'owner': 'a', 'units': 3, 'price': 100}}
        axiom_records.opening_holdings(w)
        self.assertTrue(econ_base.transfer_object(
            w, 'a', 'b', 'O1', 1, reason='sale'))
        self.assertTrue(econ_base.move_owner_stock(
            w, 'a', 'b', 'O1', 1, dest='borrowed_equipment'))
        self.assertEqual(econ_base.consume_holding(w, 'b', 'O1'),
                         'inventory')
        state = w['axiom_records']
        self.assertEqual(axiom_records.replay_holdings(state),
                         axiom_records.current_holdings(w))
        reasons = [row[6] for row in state['holding_change']]
        self.assertIn('borrow', reasons)
        self.assertIn('worn', reasons)

    def test_nothing_recorded_before_opening_on_cli_path(self):
        # Warmup grafting happens after configure(started=False) and
        # before the first begin(): its holding changes must not be
        # recorded, or replay would double-count against the opening
        # snapshot (CodeRabbit review on fork#100).
        w = world()
        axiom_records.configure(w, True, started=False)
        w['actors'] = {'a': {'inventory': {}, 'known_objects': ['O1']},
                       'b': {'inventory': {}, 'known_objects': []}}
        w['objects'] = {'O1': {'id': 'O1', 'kind': 'equipment',
                               'owner': 'a', 'units': 2, 'price': 100}}
        self.assertTrue(econ_base.transfer_object(
            w, 'a', 'b', 'O1', 1, reason='sale'))
        self.assertEqual(w['axiom_records']['holding_change'], [])
        axiom_records.opening_holdings(w)
        self.assertEqual(
            axiom_records.replay_holdings(w['axiom_records']),
            axiom_records.current_holdings(w))


class PreferenceSnapshots(unittest.TestCase):
    def test_year_boundary_snapshot(self):
        w = world()
        w['actors'] = {
            'a': {'preferences': {'work': 0.5, 'learn': 0.7},
                  'life': {'goal': 'curiosity'}},
            'b': {'preferences': {'work': 0.4, 'learn': 0.3}},
        }
        axiom_records.snapshot_preferences(w)
        axiom_records.snapshot_preferences(w)  # once per period
        state = w['axiom_records']
        self.assertEqual(state['preference_keys'], ['learn', 'work'])
        snapshot = state['preference_snapshots']['0']
        self.assertEqual(snapshot['a']['preferences'], [0.7, 0.5])
        self.assertEqual(snapshot['a']['goal'], 'curiosity')
        self.assertIsNone(snapshot['b']['goal'])
        w['period'] = 1
        axiom_records.snapshot_preferences(w)
        self.assertNotIn('1', state['preference_snapshots'])


class AdditionalObservations(unittest.TestCase):
    def test_counts(self):
        w = {'institutions': {}, 'contracts': {
            'C1': {'status': 'open'}, 'C2': {'status': 'paid'}}}
        stances.configure(w, True)
        w['institutions']['g1'] = {
            'status': 'active', 'account': 'g1:account',
            'stances': {'medium': {'versions': [
                {'action': 'adopt', 'version': 1, 'period': 1,
                 'scope': {},
                 'content': {'designations': [
                     {'object': 'O9', 'functions': ['settle'],
                      'dues_units': 2}]}}]}}}
        w['dissonance_version'] = 1
        w['dissonance'] = {'events': [
            {'status': 'open', 'resolution': None},
            {'status': 'closed', 'resolution': 'belief_change'},
            {'status': 'closed', 'resolution': 'death'}]}
        w['constraint_tools_version'] = 1
        w['constraint_tools'] = {
            'enforcements': [{'kind': 'automatic'},
                             {'kind': 'discretionary'}],
            'cases': [{}], 'handled_cases': ['x']}
        events = [
            {'kind': 'institution_dues_medium', 'object': 'O9',
             'units': 2},
            {'kind': 'payment', 'reason': '自主制度会費',
             'payee': 'g1:account'},
            {'kind': 'contract_issued'},
            {'kind': 'contract_paid', 'denomination': 'labor',
             'sector': 'food', 'output_added': 30},
            {'kind': 'contract_defaulted', 'denomination': 'labor'},
        ]
        out = n9a_axes.compute_additional_observations(w, events)
        self.assertEqual(out['dissonance']['total'], 3)
        self.assertEqual(out['dissonance']['open'], 1)
        self.assertEqual(
            out['dissonance']['closed_by_resolution']
            ['belief_change'], 1)
        self.assertEqual(out['dissonance']['closed_other_resolution'], 1)
        self.assertEqual(out['constraint_tools']['cases'], 1)
        self.assertEqual(
            out['premise_events']['by_type']['medium']
            ['current_stance_institutions'], 1)
        self.assertEqual(out['media_dues']['medium_payments'], 1)
        self.assertEqual(
            out['media_dues']
            ['cash_dues_to_dues_units_institutions_final']['count'], 1)
        self.assertEqual(
            out['labor_settlement']['output_added_by_sector'],
            {'food': 30})
        self.assertEqual(
            out['labor_settlement']['labor_without_sector']
            ['contract_defaulted'], 1)
        self.assertEqual(out['contracts']['open_in_final_world'], 1)
        self.assertEqual(
            out['contracts']['unsettled_issued_minus_terminal'], -1)


class Version2ChoiceTables(unittest.TestCase):
    def test_feasibility_split_and_occasions(self):
        w = world()
        self.assertEqual(w['axiom_record_version'], 2)
        # equipment feasible under both definitions; publication
        # feasible by willingness but not by cash (feasible_v2
        # False); club_material feasible under neither.
        axiom_records.record_choice(w, 'a', 'purchase', [
            {'key': 'equipment', 'object': 'O1', 'feasible': True,
             'feasible_v2': True, 'evaluation': 10,
             'price_cents': 100},
            {'key': 'publication', 'object': 'O2', 'feasible': True,
             'feasible_v2': False, 'evaluation': 50,
             'price_cents': 900},
            {'key': 'club_material', 'object': 'O3',
             'feasible': False, 'feasible_v2': False,
             'evaluation': -5, 'price_cents': 10,
             'infeasible_category': 'unaffordable'},
        ], 'equipment', outcome='chosen',
            individual_alternatives=[
                {'key': 'equipment', 'object': 'O1',
                 'feasible': True, 'feasible_v2': True,
                 'evaluation': 10, 'price_cents': 100},
                {'key': 'equipment', 'object': 'O4',
                 'feasible': True, 'feasible_v2': True,
                 'evaluation': 30, 'price_cents': 80},
                {'key': 'publication', 'object': 'O2',
                 'feasible': True, 'feasible_v2': False,
                 'evaluation': 50, 'price_cents': 900},
            ], chosen_individual='O1')
        state = w['axiom_records']
        # Version 1 tables keep their shape and counts.
        self.assertEqual(
            state['choice_presented']
            ['a|purchase|equipment|publication'],
            [1, 1, 0, 0, 0])
        split = state['choice_presented_by_feasibility']
        self.assertEqual(
            split['a|purchase|equipment|publication|x_only'],
            [1, 1, 0, 0, 0, 0, 0])
        self.assertEqual(
            split['a|purchase|club_material|equipment|y_only'][0], 1)
        self.assertEqual(
            split['a|purchase|club_material|publication|neither'][0],
            1)
        # The split sums back to the version 1 presented table.
        for key, row in state['choice_presented'].items():
            total = sum(
                value[0] for split_key, value in split.items()
                if split_key.rsplit('|', 1)[0] == key)
            self.assertEqual(total, row[0], key)
        occasions = state['choice_occasions']
        self.assertEqual(
            occasions['a|purchase|one|not_offered|chosen'][0], 1)
        # Individual regret: feasible individuals are O1 and O4
        # (O2 fails the cash condition); best 30, chosen 10.
        regret = state['choice_regret_individual']
        self.assertEqual(regret['a|two|one'],
                         [1, 0, 20, 20, 1, 30, 10])
        # Kind-unit regret (version 1) uses willingness alone, so
        # publication (50) counts as feasible there and the regret
        # is 40; the version 2 cash condition removes it.
        self.assertEqual(
            state['choice_regret']['a|purchase'][2], 40)

    def test_occasion_outcomes(self):
        w = world()
        axiom_records.record_choice(w, 'a', 'purchase', [
            {'key': 'x', 'feasible': False, 'evaluation': -1,
             'infeasible_category': 'unaffordable'},
        ], None, outcome='unaffordable')
        axiom_records.record_choice(w, 'a', 'purchase', [],
                                    None, outcome='no_stock')
        axiom_records.record_choice(w, 'a', 'life_goal', [
            {'key': 'rest', 'feasible': True, 'evaluation': 1},
            {'key': 'security', 'feasible': True, 'evaluation': 2},
        ], 'rest')
        occasions = w['axiom_records']['choice_occasions']
        self.assertEqual(
            occasions['a|purchase|zero|not_offered|unaffordable'][0],
            1)
        self.assertEqual(
            occasions['a|purchase|zero|not_offered|no_stock'][0], 1)
        self.assertEqual(
            occasions['a|life_goal|two_or_more|not_offered|chosen'][0],
            1)

    def test_loan_offers_recorded_separately(self):
        w = world()
        w['actors'] = {
            'a': {'alive': True, 'location': 's',
                  'known_objects': ['O1']},
            'b': {'alive': True, 'location': 's', 'known_objects': []},
        }
        w['objects'] = {'O1': {'id': 'O1', 'kind': 'equipment',
                               'owner': 'a', 'units': 2, 'price': 500}}
        w['ties'] = {'b:a': {'trust': 0.9}}
        w['money'] = {'a': 10000, 'b': 0}
        self.assertTrue(contracts.issue(
            w, engine, 'a', 'b', 'O1', 'loan', term=2))
        self.assertFalse(contracts.issue(
            w, engine, 'a', 'b', 'O1', 'loan', term=2))
        state = w['axiom_records']
        loans = state['loan_offers']
        self.assertEqual(
            loans['a|b|equipment|two_to_three|accepted'],
            [1, 1, 0, 0])
        self.assertEqual(
            loans['a|b|equipment|two_to_three|infeasible_other'][0],
            1)
        # The version 1 contract denominator does not gain loans.
        self.assertEqual(state['contract_offers'], {})
        # The planned term is not a field of the contract row; the
        # due period is. The bucket comes from the issue call.
        row = next(iter(w['contracts'].values()))
        self.assertNotIn('term', row)
        self.assertEqual(row['due'], w['period'] + 1 + 2)


class MediaBreakdown(unittest.TestCase):
    def test_motion_vote_and_period_rows(self):
        import structural_evolution as se
        w = engine.init(42, 44)
        w['social_dynamics_version'] = 1
        se.configure(w)
        stances.configure(w, True)
        media.configure(w, True)
        axiom_records.configure(w, True)
        engine.begin(w)
        institutions.found(
            w, '01', 'a',
            dict(op='organize', kind='mutual_aid', dues_cents=10),
            engine.log)
        g = w['institutions']['a']
        g['members'] = ['01', '02', '03', '04']
        g['history'] = [dict(period=1, contributors=4, transfers=0,
                             distributed=0, balance=0)]
        w['objects']['fuel-token'] = {
            'id': 'fuel-token', 'kind': 'fuel', 'topic': 'energy',
            'owner': '01', 'units': 0, 'price': 10}
        w['objects']['other-fuel'] = {
            'id': 'other-fuel', 'kind': 'fuel', 'topic': 'heat',
            'owner': '03', 'units': 0, 'price': 10}
        w['actors']['01']['inventory'] = {'fuel-token': 3}
        w['actors']['02']['inventory'] = {'fuel-token': 1}
        w['actors']['03']['inventory'] = {'other-fuel': 2}
        w['actors']['04']['inventory'] = {}
        w['period'] = 50

        class Api:
            def live(self, actor):
                return True

            def amount(self, w_, k):
                return 10 ** 9

            def rng(self, w_, key):
                class Rng:
                    def random(self):
                        return 0.0
                return Rng()

            def log(self, *args, **kwargs):
                pass

        api = Api()
        value = dict(action='adopt', type='medium', content={
            'designations': [{'object': 'fuel-token',
                              'functions': ['settle'],
                              'dues_units': 2}]})
        self.assertTrue(governance.propose(
            w, api, '01', 'a', 'stance', value, 'ordinary:test'))
        breakdown = w['axiom_records']['media_breakdown']
        motion = breakdown['motions'][-1]
        self.assertEqual(motion['object'], 'fuel-token')
        self.assertEqual(motion['dues_units'], 2)
        self.assertEqual(motion['members'], 4)
        self.assertEqual(motion['holders'], 2)
        self.assertEqual(motion['distribution'], [2, 1, 1])
        self.assertEqual(motion['kind_holders'], 3)
        self.assertEqual(motion['topic_holders'], 2)
        w['period'] += 1
        governance.vote(w, api, 'a', g)
        self.assertEqual(g['motions'][-1]['status'], 'passed')
        vote = breakdown['votes'][-1]
        self.assertTrue(vote['passed'])
        self.assertEqual(vote['action'], 'adopt')
        # Dues collection: 01 pays in the medium, 02 holds too
        # little, 03 and 04 hold none of the designated object.
        w['neighbors'] = {k: [] for k in w['actors']}
        for k in g['members']:
            w['actors'][k]['solidarity'] = 0
            w['actors'][k]['finances']['annual_expenses'] = 100
            w['actors'][k]['arrears'] = 0
            w['actors'][k]['hours'] = 900
            w['money'][k] = 10000
        w['money'][g['account']] = 0
        institutions.run(w, engine.pay, engine.log, engine.rng,
                         engine.live)
        period_row = breakdown['periods'][-1]
        self.assertEqual(period_row['institution'], 'a')
        self.assertEqual(period_row['members'], 4)
        self.assertEqual(period_row['able'], 1)
        self.assertEqual(period_row['medium_paid'], 1)
        self.assertEqual(period_row['cash_paid'], 3)
        self.assertEqual(period_row['unpaid_reasons'], {
            'insufficient_holding': 1,
            'no_designated_object': 2,
        })
        self.assertEqual(period_row['medium_stock'], 2)
        self.assertEqual(period_row['kind_holders'], 3)


class TrajectoryInvariance(unittest.TestCase):
    def run_world(self, axiom_on):
        w = engine.init(40001, actors=60, log_mode='full')
        if axiom_on:
            axiom_records.configure(w, True)
        for _ in range(4):
            engine.step(w)
        return w

    def test_enabling_records_with_media_does_not_change_trajectory(self):
        def run_media(axiom_on):
            w = engine.init(40001, actors=60, log_mode='full')
            stances.configure(w, True)
            media.configure(w, True)
            if axiom_on:
                axiom_records.configure(w, True)
            for _ in range(4):
                engine.step(w)
            return w

        plain = run_media(False)
        recorded = run_media(True)
        self.assertIn('media_breakdown', recorded['axiom_records'])
        stripped = copy.deepcopy(recorded)
        stripped.pop('axiom_records')
        stripped.pop('axiom_record_version')
        for event in stripped.get('events', []):
            for field in ('source_layer', 'pool_units_before',
                          'pool_units_after'):
                event.pop(field, None)
        self.assertEqual(stripped, plain)

    def test_enabling_records_does_not_change_trajectory(self):
        plain = self.run_world(False)
        recorded = self.run_world(True)
        self.assertIn('axiom_records', recorded)
        self.assertTrue(recorded['axiom_records']['choice_pairs'])
        self.assertTrue(recorded['axiom_records']['holding_change'])
        self.assertIn('0', recorded['axiom_records']
                      ['preference_snapshots'])
        stripped = copy.deepcopy(recorded)
        stripped.pop('axiom_records')
        stripped.pop('axiom_record_version')
        for event in stripped.get('events', []):
            for field in ('source_layer', 'pool_units_before',
                          'pool_units_after'):
                event.pop(field, None)
        self.assertEqual(stripped, plain)


if __name__ == '__main__':
    unittest.main()
