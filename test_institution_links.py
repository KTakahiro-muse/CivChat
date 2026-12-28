"""N11 (cross-cutting transitions and inheritance) tests.

Acceptance (plan section 1.7, unit N11): the section 8.7 chain
experiment passes -- authority and duties are generated and
inherited in a chain without dues, an account vote or a standing
ballot; a world-level legitimacy verdict does not exist in the base
layer. Transitions are atomic, conditions can reference other
slots, lineage is a multi-parent DAG, and legitimacy is three
separate record kinds. Flag-off equality is checked via
tools/flag_baseline (new 'institution_links' configuration).
"""
import random
import unittest

import engine as e
import institution_links as links
import institution_slots
import institutions as inst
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


def make_world():
    w = e.init(42, 44)
    w['social_dynamics_version'] = 1
    se.configure(w)
    institution_slots.configure(w, True)
    links.configure(w, True)
    e.begin(w)
    inst.found(w, '01', 'a', dict(op='organize',
                                  kind='knowledge_commons',
                                  dues_cents=0), e.log)
    g = w['institutions']['a']
    g['members'] = ['01', '02', '03']
    return w, g


class ChainExperiment(unittest.TestCase):
    """Design 8.7: rights and duties chain-generate and inherit,
    with no dues, no account vote and no standing ballot."""

    def test_chain_and_inheritance(self):
        w, g = make_world()
        api = Api()
        self.assertEqual(g['dues'], 0)
        # Generation: when the records slot is an archive, the
        # archivist gains record access and the management duty --
        # one cross transition spanning slots.
        rule = links.register_rule(
            w, 'a',
            {'all': [{'slot': 'records', 'equals': 'archive'}]},
            [{'op': 'grant_right', 'holder': '02',
              'right': 'records_access'},
             {'op': 'impose_duty', 'holder': '02',
              'duty': 'management'}])
        made = links.run_rules(w, 'a')
        self.assertEqual(len(made), 1)
        self.assertEqual(made[0]['outcome'], 'applied')
        self.assertEqual(links.rights_of(w, '02'), ['records_access'])
        self.assertEqual(links.duties_of(w, '02'), ['management'])
        # Inheritance: the holder dies; right, duty and the
        # deceased's share of the institution's funds move to the
        # successor in one transition. With no recorded
        # contributions the share is an equal split among the
        # three members: 500 // 3, remainder to the lowest ids,
        # so '02' carries 167 and the account keeps the rest.
        w['money'][g['account']] = 500
        w['money']['03'] = 0
        links.register_rule(w, 'a', None, [], kind='inheritance',
                            successor='03')
        w['actors']['02']['alive'] = False
        made = links.inheritance_sweep(w, fake_rng, FakeLog(), api)
        self.assertEqual(len(made), 1)
        self.assertEqual(made[0]['cause'], 'inheritance')
        self.assertEqual(links.rights_of(w, '03'), ['records_access'])
        self.assertEqual(links.duties_of(w, '03'), ['management'])
        self.assertEqual(links.rights_of(w, '02'), [])
        self.assertEqual(w['money']['03'], 167)
        self.assertEqual(w['money'][g['account']], 333)
        self.assertEqual(links.ancestors(w, '03'), ['02'])


class ConditionsAndAtomicity(unittest.TestCase):
    def test_ref_condition_reads_another_slot(self):
        w, g = make_world()
        # enforcement slot's choice equals the records slot's choice
        # only after an override aligns them.
        rule = links.register_rule(
            w, 'a',
            {'all': [{'slot': 'enforcement', 'ref': 'records'}]},
            [{'op': 'grant_right', 'holder': '01', 'right': 'audit'}])
        self.assertEqual(links.run_rules(w, 'a'), [])
        links.execute_transition(
            w, 'a', [{'op': 'set_slot', 'slot': 'enforcement',
                      'choice': 'archive'}])
        self.assertEqual(links.slot_choice(w, g, 'enforcement'), 'archive')
        made = links.run_rules(w, 'a')
        self.assertEqual(len(made), 1)
        self.assertEqual(links.rights_of(w, '01'), ['audit'])

    def test_atomic_rejection_applies_nothing(self):
        w, g = make_world()
        w['money']['01'] = 10
        record = links.execute_transition(w, 'a', [
            {'op': 'grant_right', 'holder': '01', 'right': 'audit'},
            {'op': 'transfer_asset', 'from': '01', 'to': '02',
             'amount': 9999}])
        self.assertEqual(record['outcome'], 'rejected')
        self.assertEqual(links.rights_of(w, '01'), [])
        self.assertEqual(w['money']['01'], 10)


class CumulativeValidation(unittest.TestCase):
    """U-01/U-02/U-03: atomicity against the cumulative effect,
    complete pre-validation, and no phantom accounts."""

    def test_two_transfers_that_together_overdraw_are_rejected(self):
        w, g = make_world()
        w['money']['01'] = 100
        w['money']['02'] = 0
        w['money']['03'] = 0
        record = links.execute_transition(w, 'a', [
            {'op': 'transfer_asset', 'from': '01', 'to': '02',
             'amount': 80},
            {'op': 'transfer_asset', 'from': '01', 'to': '03',
             'amount': 80}])
        self.assertEqual(record['outcome'], 'rejected')
        self.assertEqual(record['reason'], 'insufficient funds')
        self.assertEqual(w['money']['01'], 100)
        self.assertEqual(w['money']['02'], 0)
        self.assertEqual(w['money']['03'], 0)

    def test_missing_choice_is_rejected_before_any_application(self):
        w, g = make_world()
        record = links.execute_transition(w, 'a', [
            {'op': 'grant_right', 'holder': '01', 'right': 'audit'},
            {'op': 'set_slot', 'slot': 'records'}])
        self.assertEqual(record['outcome'], 'rejected')
        self.assertEqual(links.rights_of(w, '01'), [])

    def test_apply_failure_rolls_back_and_is_recorded(self):
        w, g = make_world()
        w['money']['01'] = 50
        original = links._apply_op

        def flaky(w_, g_, rid, op):
            if op['op'] == 'transfer_asset':
                raise RuntimeError('boom')
            return original(w_, g_, rid, op)

        links._apply_op = flaky
        try:
            record = links.execute_transition(w, 'a', [
                {'op': 'grant_right', 'holder': '01', 'right': 'audit'},
                {'op': 'transfer_asset', 'from': '01', 'to': '02',
                 'amount': 10}])
        finally:
            links._apply_op = original
        self.assertEqual(record['outcome'], 'rejected')
        self.assertIn('apply failed', record['reason'])
        self.assertEqual(links.rights_of(w, '01'), [])
        self.assertEqual(w['money']['01'], 50)
        self.assertEqual(len(w['institution_links']['executions']), 1)

    def test_transfer_to_unknown_account_is_rejected(self):
        w, g = make_world()
        w['money']['01'] = 50
        record = links.execute_transition(w, 'a', [
            {'op': 'transfer_asset', 'from': '01', 'to': 'ghost',
             'amount': 10}])
        self.assertEqual(record['outcome'], 'rejected')
        self.assertNotIn('ghost', w['money'])
        self.assertEqual(w['money']['01'], 50)


class ConditionValidation(unittest.TestCase):
    """U-04: unknown condition shapes fail closed, at evaluation
    time and at registration time."""

    def test_unknown_clause_never_holds(self):
        w, g = make_world()
        self.assertFalse(links.evaluate_condition(
            w, g, {'all': [{'slots': 'records', 'equals': 'archive'}]}))
        self.assertFalse(links.evaluate_condition(w, g, {'any': []}))
        self.assertTrue(links.evaluate_condition(
            w, g, {'all': [{'slot': 'records', 'equals': 'archive'}]}))

    def test_register_rule_rejects_unknown_clause(self):
        w, g = make_world()
        with self.assertRaises(ValueError):
            links.register_rule(
                w, 'a', {'all': [{'bogus': 1}]},
                [{'op': 'grant_right', 'holder': '01', 'right': 'audit'}])
        self.assertEqual(w['institution_links']['rules'], [])


class InheritanceScope(unittest.TestCase):
    """U-05..U-09: shares, per-institution scope, seen keying and
    timing, lineage only for applied inheritances."""

    def test_contribution_weighted_share(self):
        w, g = make_world()
        api = Api()
        g['contributions'] = {'02': 300}
        w['money'][g['account']] = 500
        w['money']['03'] = 0
        links.register_rule(w, 'a', None, [], kind='inheritance',
                            successor='03')
        w['actors']['02']['alive'] = False
        made = links.inheritance_sweep(w, fake_rng, FakeLog(), api)
        self.assertEqual(len(made), 1)
        self.assertEqual(w['money']['03'], 500)
        self.assertEqual(w['money'][g['account']], 0)

    def test_unlinked_holder_is_not_inherited_here(self):
        w, g = make_world()
        api = Api()
        w['actors']['09'] = {'alive': True}
        links.execute_transition(w, 'a', [
            {'op': 'grant_right', 'holder': '09', 'right': 'audit'}])
        w['actors']['09']['alive'] = False
        links.register_rule(w, 'a', None, [], kind='inheritance',
                            successor='03')
        made = links.inheritance_sweep(w, fake_rng, FakeLog(), api)
        self.assertEqual(made, [])
        self.assertEqual(links.rights_of(w, '09'), ['audit'])

    def test_each_institution_settles_its_own_account(self):
        w, g = make_world()
        api = Api()
        inst.found(w, '02', 'b', dict(op='organize',
                                      kind='knowledge_commons',
                                      dues_cents=0), e.log)
        gb = w['institutions']['b']
        gb['members'] = ['02', '03']
        w['money'][g['account']] = 300
        w['money'][gb['account']] = 200
        w['money']['01'] = 0
        w['money']['03'] = 0
        links.execute_transition(w, 'a', [
            {'op': 'grant_right', 'holder': '02', 'right': 'audit'}])
        links.register_rule(w, 'a', None, [], kind='inheritance',
                            successor='01')
        links.register_rule(w, 'b', None, [], kind='inheritance',
                            successor='03')
        w['actors']['02']['alive'] = False
        made = links.inheritance_sweep(w, fake_rng, FakeLog(), api)
        self.assertEqual(len(made), 2)
        self.assertEqual(w['money']['01'], 100)
        self.assertEqual(w['money']['03'], 100)
        self.assertEqual(links.rights_of(w, '01'), ['audit'])
        self.assertEqual(links.ancestors(w, '01'), ['02'])
        self.assertEqual(links.ancestors(w, '03'), ['02'])

    def test_unresolvable_inheritance_is_retried_not_seen(self):
        w, g = make_world()
        api = Api()
        links.execute_transition(w, 'a', [
            {'op': 'grant_right', 'holder': '02', 'right': 'audit'}])
        links.register_rule(w, 'a', None, [], kind='inheritance')
        g['members'] = ['02']
        w['actors']['02']['alive'] = False
        made = links.inheritance_sweep(w, fake_rng, FakeLog(), api)
        self.assertEqual(made, [])
        self.assertEqual(w['institution_links']['inheritance_seen'], [])
        g['members'] = ['02', '03']
        made = links.inheritance_sweep(w, fake_rng, FakeLog(), api)
        self.assertEqual(len(made), 1)
        self.assertEqual(links.rights_of(w, '03'), ['audit'])
        self.assertEqual(links.ancestors(w, '03'), ['02'])

    def test_rejected_inheritance_records_no_lineage(self):
        w, g = make_world()
        api = Api()
        links.execute_transition(w, 'a', [
            {'op': 'grant_right', 'holder': '02', 'right': 'audit'}])
        links.register_rule(w, 'a', None, [], kind='inheritance',
                            successor='03')
        w['money'][g['account']] = 300
        del w['money']['03']
        w['actors']['02']['alive'] = False
        made = links.inheritance_sweep(w, fake_rng, FakeLog(), api)
        self.assertEqual(made, [])
        self.assertEqual(links.ancestors(w, '03'), [])
        self.assertEqual(w['institution_links']['inheritance_seen'], [])
        # The season end also runs the registration path: the rule
        # already exists, and the social record is made from the
        # two living members (axis 10 route, 2026-12-28).
        self.assertEqual(
            links.season_end(w, fake_rng, FakeLog(), api),
            {'inheritances': 0, 'registered_rules': 0,
             'legitimacy_records': 1})

    def test_unknown_successor_falls_back_to_a_member(self):
        w, g = make_world()
        api = Api()
        links.execute_transition(w, 'a', [
            {'op': 'grant_right', 'holder': '02', 'right': 'audit'}])
        links.register_rule(w, 'a', None, [], kind='inheritance',
                            successor='ghost')
        w['actors']['02']['alive'] = False
        made = links.inheritance_sweep(w, fake_rng, FakeLog(), api)
        self.assertEqual(len(made), 1)
        self.assertNotIn('ghost', w['money'])
        self.assertEqual(links.rights_of(w, '01'), ['audit'])


class LineageAndLegitimacy(unittest.TestCase):
    def test_multi_parent_dag(self):
        w, _g = make_world()
        links.record_lineage(w, 'c', ['a', 'b'], 'merge')
        links.record_lineage(w, 'd', ['c'], 'split')
        self.assertEqual(sorted(links.ancestors(w, 'd')), ['a', 'b', 'c'])

    def test_lineage_cycles_are_refused(self):
        w, _g = make_world()
        self.assertIsNotNone(links.record_lineage(w, 'x', ['y'], 'split'))
        self.assertIsNone(links.record_lineage(w, 'y', ['x'], 'split'))
        self.assertIsNone(links.record_lineage(w, 'x', ['x'], 'split'))
        self.assertEqual(len(w['institution_links']['lineage']), 1)
        self.assertEqual(links.ancestors(w, 'x'), ['y'])
        self.assertEqual(links.ancestors(w, 'y'), [])

    def test_three_kinds_kept_separate(self):
        w, _g = make_world()
        links.record_legitimacy(w, 'a', 'genealogical', 'unbroken line')
        links.record_legitimacy(w, 'a', 'procedural', 'vote under v2')
        self.assertEqual(len(links.legitimacy_records(w, 'genealogical')),
                         1)
        self.assertEqual(len(links.legitimacy_records(w, 'social')), 0)
        with self.assertRaises(ValueError):
            links.record_legitimacy(w, 'a', 'overall', 'because')

    def test_no_world_level_verdict_exists(self):
        self.assertFalse(hasattr(links, 'legitimacy_verdict'))
        self.assertFalse(hasattr(links, 'is_legitimate'))
        self.assertFalse(hasattr(links, 'legitimate'))

    def test_records_survive_dissolution(self):
        w, g = make_world()
        links.record_legitimacy(w, 'a', 'social', 'recognized by peers')
        g['status'] = 'dissolved'
        self.assertEqual(len(links.legitimacy_records(w, 'social', 'a')), 1)


class FlagOff(unittest.TestCase):
    def test_inert_without_slots(self):
        w = e.init(42, 44)
        self.assertEqual(links.season_end(w, fake_rng, FakeLog(), Api()), {})
        self.assertNotIn('institution_links', w)


class RegistrationPath(unittest.TestCase):
    """Axis 10 route (2026-12-28): season_end registers the
    inheritance rule and the legitimacy records, once each, from
    the institution's own records; the sweep then settles."""

    def test_rule_registered_once_and_inheritance_settles(self):
        w, g = make_world()
        api = Api()
        out = links.season_end(w, fake_rng, FakeLog(), api)
        self.assertEqual(out['registered_rules'], 1)
        rules = w['institution_links']['rules']
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0]['kind'], 'inheritance')
        self.assertIsNone(rules[0]['condition'])
        self.assertEqual(rules[0]['operations'], [])
        self.assertIsNone(rules[0]['successor'])
        # A second season end registers nothing new.
        out = links.season_end(w, fake_rng, FakeLog(), api)
        self.assertEqual(out['registered_rules'], 0)
        self.assertEqual(len(w['institution_links']['rules']), 1)
        # A member dies: the registered rule settles the share to
        # the first living member and records the lineage.
        w['money'][g['account']] = 300
        w['money']['01'] = 0
        w['actors']['02']['alive'] = False
        out = links.season_end(w, fake_rng, FakeLog(), api)
        self.assertEqual(out['inheritances'], 1)
        self.assertEqual(w['money']['01'], 150)
        self.assertEqual(links.ancestors(w, '01'), ['02'])
        executions = w['institution_links']['executions']
        self.assertEqual(len(executions), 1)
        self.assertEqual(executions[0]['outcome'], 'applied')

    def test_legitimacy_from_records_once_per_kind(self):
        w, g = make_world()
        api = Api()
        # No passed motion and no parent yet: only the social
        # record (three living members) is grounded.
        out = links.season_end(w, fake_rng, FakeLog(), api)
        self.assertEqual(out['legitimacy_records'], 1)
        self.assertEqual(
            len(links.legitimacy_records(w, 'social', 'a')), 1)
        self.assertEqual(
            links.legitimacy_records(w, 'procedural', 'a'), [])
        self.assertEqual(
            links.legitimacy_records(w, 'genealogical', 'a'), [])
        # The grounds appear; each kind is recorded once, and a
        # further season end adds nothing.
        g['motions'] = [dict(field='dues', value=5, actor='01',
                             origin='ordinary', period=3,
                             status='passed', yes=3, no=0)]
        g['parent'] = 'root'
        out = links.season_end(w, fake_rng, FakeLog(), api)
        self.assertEqual(out['legitimacy_records'], 2)
        out = links.season_end(w, fake_rng, FakeLog(), api)
        self.assertEqual(out['legitimacy_records'], 0)
        for kind in links.LEGITIMACY_KINDS:
            self.assertEqual(
                len(links.legitimacy_records(w, kind, 'a')), 1)

    def test_no_registration_for_dissolved_or_single_member(self):
        w, g = make_world()
        api = Api()
        g['status'] = 'dissolved'
        out = links.season_end(w, fake_rng, FakeLog(), api)
        self.assertEqual(out['registered_rules'], 0)
        self.assertEqual(links.legitimacy_records(w, 'social'), [])
        w, g = make_world()
        g['members'] = ['01']
        out = links.season_end(w, fake_rng, FakeLog(), api)
        self.assertEqual(out['registered_rules'], 1)
        self.assertEqual(links.legitimacy_records(w, 'social'), [])


if __name__ == '__main__':
    unittest.main()
