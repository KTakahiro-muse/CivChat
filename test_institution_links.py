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
        # institution's funds move to the successor in one
        # transition.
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
        self.assertEqual(w['money']['03'], 500)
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


class LineageAndLegitimacy(unittest.TestCase):
    def test_multi_parent_dag(self):
        w, _g = make_world()
        links.record_lineage(w, 'c', ['a', 'b'], 'merge')
        links.record_lineage(w, 'd', ['c'], 'split')
        self.assertEqual(sorted(links.ancestors(w, 'd')), ['a', 'b', 'c'])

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


if __name__ == '__main__':
    unittest.main()
