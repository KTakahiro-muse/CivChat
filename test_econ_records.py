import copy
import json
import unittest

import appellations
import contracts
import econ_records as er
import engine as e
import institution_slots as slots
import institutions
import run_compare
import semantics


def sample_exchange(**overrides):
    entry = dict(
        version=1, id='X1', period=2, form='sale',
        legs=[{'from': '02', 'to': '01',
               'item': {'type': 'currency', 'cents': 100}},
              {'from': '01', 'to': '02',
               'item': {'type': 'object', 'object': 'O1', 'units': 1}}],
        obligation=None, refs=[])
    entry.update(overrides)
    return entry


def sample_obligation(**overrides):
    entry = dict(
        version=1, id='C1', period=2, kind='cash_loan', creditor='01',
        debtor='02', beneficiary='02',
        subject={'type': 'currency', 'cents': 500, 'action': 'pay'},
        denomination='currency', due=6,
        states=[{'state': 'established', 'period': 2}], refs=[])
    entry.update(overrides)
    return entry


def sample_naming(**overrides):
    entry = dict(
        version=1, id='A1', period=2, act='naming',
        target_kind='institution', target='g1', field='name',
        value='River Guild', by='g1', origin='interpret', scope=None,
        evidence=[], refs=[])
    entry.update(overrides)
    return entry


class FormTests(unittest.TestCase):
    def test_validate_accepts_samples(self):
        er.validate_exchange(sample_exchange())
        er.validate_obligation(sample_obligation())
        er.validate_naming(sample_naming())

    def test_validate_rejects(self):
        with self.assertRaises(ValueError):
            er.validate_exchange(sample_exchange(extra=1))
        with self.assertRaises(ValueError):
            er.validate_exchange(sample_exchange(narrative='why'))
        with self.assertRaises(ValueError):
            er.validate_exchange(sample_exchange(form='barter'))
        with self.assertRaises(ValueError):
            er.validate_exchange(sample_exchange(legs=[]))
        with self.assertRaises(ValueError):
            er.validate_exchange(sample_exchange(legs=[
                {'from': '01', 'to': '01',
                 'item': {'type': 'currency', 'cents': 1}}]))
        with self.assertRaises(ValueError):
            er.validate_exchange(sample_exchange(legs=[
                {'from': '02', 'to': '01',
                 'item': {'type': 'value', 'points': 3}}]))
        with self.assertRaises(ValueError):
            er.validate_obligation(sample_obligation(kind='mortgage'))
        with self.assertRaises(ValueError):
            er.validate_obligation(sample_obligation(
                denomination='score'))
        with self.assertRaises(ValueError):
            er.validate_obligation(sample_obligation(
                states=[{'state': 'fulfilled', 'period': 2}]))
        with self.assertRaises(ValueError):
            er.validate_naming(sample_naming(act='renaming'))
        with self.assertRaises(ValueError):
            er.validate_naming(sample_naming(field='title'))
        with self.assertRaises(ValueError):
            er.validate_naming(sample_naming(meaning='a guild'))

    def test_flag(self):
        w = {}
        self.assertFalse(er.enabled(w))
        er.configure(w, True)
        self.assertTrue(er.enabled(w))
        er.configure(w, False)
        self.assertFalse(er.enabled(w))
        with self.assertRaises(ValueError):
            er.configure(w, 1)


class HookTests(unittest.TestCase):
    """Drive the real sale/contract paths in a small engine world."""

    def make_world(self, on):
        w = e.init(42, 44)
        e.begin(w)
        if on:
            er.configure(w, True)
        return w

    def drive(self, w):
        # A loan of equipment, a credit sale, and a cash loan, all
        # issued and then settled; plus one outright sale.
        loan_oid = e.make(w, '01', 'equipment', 'fixture', 1, 100)
        sale_oid = e.make(w, '01', 'creative_work', 'fixture', 1, 100)
        goods_oid = e.make(w, '01', 'equipment', 'fixture', 1, 100)
        e.relation(w, '02', '01')['trust'] = .8
        self.assertTrue(contracts.issue(w, e, '01', '02', loan_oid,
                                        'loan'))
        self.assertTrue(contracts.issue(w, e, '01', '02', sale_oid,
                                        'credit_sale'))
        self.assertTrue(contracts.cash_loan(w, e, '01', '02', 300, 1))
        self.assertTrue(e.sell(w, '01', '02', e.rng(w, 'econ-test')))
        w['period'] = 1
        contracts.settle(w, e)
        return w

    def test_records_written_when_on(self):
        w = self.drive(self.make_world(True))
        counts = er.counts(w)
        # 3 establishing exchanges + 1 sale + 3 settlement exchanges.
        self.assertEqual(counts, {'exchanges': 7, 'obligations': 3,
                                  'namings': 0})
        obs = {row['id']: row for row in er.obligations(w)}
        self.assertEqual(obs['C1']['kind'], 'loan')
        self.assertEqual(obs['C1']['denomination'], 'in_kind')
        self.assertEqual(obs['C1']['subject']['action'], 'return')
        self.assertEqual(obs['C2']['kind'], 'credit_sale')
        self.assertEqual(obs['C2']['denomination'], 'currency')
        self.assertEqual(obs['C3']['kind'], 'cash_loan')
        for row in obs.values():
            self.assertEqual([s['state'] for s in row['states']],
                             ['established', 'fulfilled'])
        forms = [row['form'] for row in er.exchanges(w)]
        self.assertEqual(forms, ['loan', 'credit_sale', 'cash_loan',
                                 'sale', 'settlement', 'settlement',
                                 'settlement'])
        # Every ref in the layer resolves against the world: 100%.
        self.assertEqual(er.check_all_refs(w), [])
        # The vessel layer agrees with the contracts ledger it mirrors.
        for cid, row in obs.items():
            self.assertEqual(w['contracts'][cid]['status'],
                             {'C1': 'returned', 'C2': 'paid',
                              'C3': 'paid'}[cid])
        # Export is plain JSON data and a pure read.
        blob = json.dumps(er.export_records(w))
        self.assertEqual(json.loads(blob)['version'], 1)
        self.assertEqual(er.counts(w), counts)

    def test_nothing_written_when_off(self):
        w = self.drive(self.make_world(False))
        for key in er.RECORD_KEYS:
            self.assertNotIn(key, w)
        self.assertEqual(er.counts(w), {'exchanges': 0, 'obligations': 0,
                                        'namings': 0})

    def test_non_interference(self):
        off = self.drive(self.make_world(False))
        on = self.drive(self.make_world(True))
        events = run_compare.compare_events(off['events'], on['events'])
        self.assertTrue(events['equal'], events)
        world = run_compare.compare_worlds(
            copy.deepcopy(off), copy.deepcopy(on),
            exclude=er.RECORD_KEYS)
        self.assertTrue(world['equal'], world)

    def test_defaulted_and_damaged_transitions(self):
        w = self.make_world(True)
        loan_oid = e.make(w, '01', 'equipment', 'fixture', 1, 100)
        e.relation(w, '02', '01')['trust'] = .8
        self.assertTrue(contracts.issue(w, e, '01', '02', loan_oid,
                                        'loan'))
        self.assertTrue(contracts.cash_loan(w, e, '01', '02', 300, 1))
        # The borrower loses the equipment and spends the cash: both
        # settlements fail, and no fulfilment exchange is recorded.
        w['actors']['02']['borrowed_equipment'][loan_oid] = 0
        w['money']['02'] = 0
        w['period'] = 1
        contracts.settle(w, e)
        obs = {row['id']: row for row in er.obligations(w)}
        self.assertEqual(obs['C1']['states'][-1]['state'], 'unfulfilled')
        self.assertEqual(obs['C1']['states'][-1]['outcome'], 'damaged')
        self.assertEqual(obs['C2']['states'][-1]['state'], 'unfulfilled')
        self.assertEqual(obs['C2']['states'][-1]['outcome'], 'defaulted')
        forms = [row['form'] for row in er.exchanges(w)]
        self.assertEqual(forms, ['loan', 'cash_loan'])
        self.assertEqual(er.check_all_refs(w), [])

    def test_settle_without_issue_record_raises(self):
        w = self.make_world(True)
        row = dict(id='C9', kind='cash_loan', status='paid')
        with self.assertRaises(ValueError):
            er.record_settle(w, row, {'id': 1, 'period': 1}, [])


class NamingTests(unittest.TestCase):
    def world(self):
        w = {'period': 3, 'event_seq': 5,
             'events': [{'id': 2, 'period': 3, 'kind': 'sale'}],
             'institutions': {'g1': {}}, 'ordinary_norms': {'n1': {}}}
        er.configure(w, True)
        return w

    def test_naming_act_recorded(self):
        w = self.world()
        appellations.assign_name(w, 'institution', 'g1', 'River Guild',
                                 by='g1', scope='town')
        rows = er.namings(w)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row['act'], 'naming')
        self.assertEqual(row['value'], 'River Guild')
        self.assertEqual(row['by'], 'g1')
        self.assertEqual(row['target'], 'g1')
        self.assertEqual(er.check_all_refs(w), [])

    def test_classification_act_recorded_with_event_ref(self):
        w = self.world()
        semantics.assign(w, 'norm', 'n1', 'category', 'mutual_aid',
                         ['event:2'])
        rows = er.namings(w)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row['act'], 'classification')
        self.assertEqual(row['field'], 'category')
        self.assertEqual(row['value'], 'mutual_aid')
        self.assertEqual(len(row['refs']), 1)
        self.assertEqual(row['refs'][0]['target'], 2)
        self.assertEqual(er.check_all_refs(w), [])

    def test_naming_not_recorded_when_off(self):
        w = self.world()
        er.configure(w, False)
        appellations.assign_name(w, 'institution', 'g1', 'River Guild')
        self.assertEqual(er.namings(w), [])


class InstitutionActWiringTests(unittest.TestCase):
    """Institution-side classification acts (design 6.6): the kind
    assigned at founding and 'recognizes' relations are recorded in
    the econ layer when it is on, and only then."""

    def world(self):
        w = {'period': 3, 'event_seq': 0, 'events': [],
             'institutions': {}, 'actors': {'01': {'location': 'x'}},
             'money': {}}
        er.configure(w, True)
        return w

    def test_founding_kind_classification_recorded(self):

        w = self.world()
        institutions.found(w, '01', 'g1',
                           {'op': 'found', 'kind': 'mutual_aid',
                            'dues_cents': 100},
                           lambda *a, **k: None)
        rows = er.namings(w)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row['act'], 'classification')
        self.assertEqual(row['target_kind'], 'institution')
        self.assertEqual(row['target'], 'g1')
        self.assertEqual(row['field'], 'kind')
        self.assertEqual(row['value'], 'mutual_aid')
        self.assertEqual(row['by'], '01')
        self.assertEqual(row['origin'], 'institution')
        self.assertEqual(row['period'], 4)

    def test_founding_not_recorded_when_off(self):

        w = self.world()
        er.configure(w, False)
        institutions.found(w, '01', 'g1',
                           {'op': 'found', 'kind': 'knowledge_commons',
                            'dues_cents': 0},
                           lambda *a, **k: None)
        self.assertEqual(er.namings(w), [])

    def test_method_formation_is_not_an_institution_act(self):
        w = self.world()
        appellations.record_formation(
            w, 'method', 'm1', dict(creator='01', holder='01',
                                    parent=None, branch='b', level=1,
                                    formed=4))
        self.assertEqual(er.namings(w), [])

    def test_recognizes_relation_recorded(self):

        w = self.world()
        w['institutions'] = {'a': {}, 'b': {}}
        slots.configure(w, True)
        self.assertTrue(slots.record_relation(w, 'a', 'b', 'recognizes'))
        rows = er.namings(w)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row['act'], 'classification')
        self.assertEqual(row['target'], 'b')
        self.assertEqual(row['field'], 'relation')
        self.assertEqual(row['value'], 'recognizes')
        self.assertEqual(row['by'], 'a')
        self.assertEqual(row['origin'], 'institution')
        self.assertEqual(row['period'], 4)

    def test_other_relation_kinds_not_recorded(self):

        w = self.world()
        w['institutions'] = {'a': {}, 'b': {}}
        slots.configure(w, True)
        self.assertTrue(slots.record_relation(w, 'a', 'b', 'priority'))
        self.assertTrue(slots.record_relation(w, 'a', 'b', 'exit_effect'))
        self.assertEqual(er.namings(w), [])

    def test_relation_not_recorded_when_econ_off(self):

        w = self.world()
        er.configure(w, False)
        w['institutions'] = {'a': {}, 'b': {}}
        slots.configure(w, True)
        self.assertTrue(slots.record_relation(w, 'a', 'b', 'recognizes'))
        self.assertEqual(len(slots.relations(w)), 1)
        self.assertEqual(er.namings(w), [])


if __name__ == '__main__':
    unittest.main()
