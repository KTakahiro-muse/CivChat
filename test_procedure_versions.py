"""N12 (procedure versions and self-amendment) tests.

Acceptance (plan section 1.7, unit N12): in a self-amendment
harness the version chain and the no-retroactivity rule hold; an
adoption judgment under the old procedure's rules is reproducible.
The world archive's loss of a version leaves validity unconfirmable
as a recorded state, not an error. Flag-off equality is checked via
tools/flag_baseline (new 'procedure_versions' configuration).
"""
import unittest

import engine as e
import governance as gov
import governance_boundary as gb
import institutions as inst
import procedure_versions as pv
import stances
import structural_evolution as se


def make_world(capacity=None):
    w = e.init(42, 44)
    w['social_dynamics_version'] = 1
    se.configure(w)
    stances.configure(w, True)
    pv.configure(w, True, archive_capacity=capacity)
    e.begin(w)
    inst.found(w, '01', 'a', dict(op='organize', kind='mutual_aid',
                                  dues_cents=10), e.log)
    g = w['institutions']['a']
    g['members'] = ['01', '02', '03']
    w['period'] = 10
    return w, g


def adopt_procedure(w, g, threshold, stamped=0.5):
    stances.apply_stance(w, g, {
        'action': 'adopt', 'type': 'procedure',
        'content': {'vote_threshold': threshold}}, stamped)
    w['period'] += 1


class SelfAmendment(unittest.TestCase):
    def test_amendment_judged_under_old_procedure(self):
        w, g = make_world()
        # Before any version: the default procedure (0.5) judges.
        self.assertTrue(pv.judge(w, g, motion_period=11,
                                 support_share=0.6))
        # Adopt v1: threshold 0.9. Its own adoption was judged under
        # the default (0.5): a 0.6 share passed it.
        adopt_procedure(w, g, 0.9)
        v1_period = pv.versions(w, g)[0]['period']
        self.assertTrue(pv.judge(w, g, v1_period, 0.6))
        # From the next boundary, v1 governs: 0.6 no longer passes.
        self.assertFalse(pv.judge(w, g, v1_period + 1, 0.6))
        self.assertTrue(pv.judge(w, g, v1_period + 1, 0.95))
        # Amending back down to 0.3 needs the old threshold (0.9):
        # a 0.6 share cannot adopt v2 while v1 governs.
        self.assertFalse(pv.judge(w, g, v1_period + 1, 0.6))

    def test_judge_tie_at_threshold_fails(self):
        # Finding 3 at the judge() level: a share exactly equal to
        # the threshold does not pass (strict comparison, as in the
        # conventional cfg judgment).
        w, g = make_world()
        self.assertFalse(pv.judge(w, g, motion_period=11,
                                  support_share=0.5))

    def test_no_retroactivity(self):
        w, g = make_world()
        adopt_procedure(w, g, 0.9)
        v1_period = pv.versions(w, g)[0]['period']
        before = pv.judge(w, g, v1_period, 0.6)
        adopt_procedure(w, g, 0.3)
        after = pv.judge(w, g, v1_period, 0.6)
        self.assertEqual(before, after)
        self.assertTrue(before)

    def test_version_chain_is_append_only(self):
        w, g = make_world()
        adopt_procedure(w, g, 0.9)
        adopt_procedure(w, g, 0.3)
        rows = pv.versions(w, g)
        self.assertEqual([r['version'] for r in rows], [1, 2])
        self.assertEqual(rows[0]['content']['vote_threshold'], 0.9)
        self.assertEqual(rows[0]['stamped_threshold'], 0.5)

    def test_validation(self):
        self.assertTrue(pv.validate_procedure({'vote_threshold': 0.7}))
        self.assertFalse(pv.validate_procedure({'vote_threshold': 0.0}))
        self.assertFalse(pv.validate_procedure({'vote_threshold': 1.5}))
        self.assertFalse(pv.validate_procedure(
            {'vote_threshold': 0.7, 'external': 'x'}))


class ArchiveLoss(unittest.TestCase):
    def test_loss_makes_validity_unconfirmable_not_error(self):
        w, g = make_world(capacity=1)
        adopt_procedure(w, g, 0.9)
        adopt_procedure(w, g, 0.3)
        lost = pv.sync_archive(w, g, 'a')
        self.assertEqual(len(lost), 1)
        self.assertEqual(lost[0]['version'], 1)
        view1 = pv.validity_view(w, g, 'a', 1)
        self.assertEqual(view1['audit'], 'preserved')
        self.assertEqual(view1['world'], 'unconfirmable')
        view2 = pv.validity_view(w, g, 'a', 2)
        self.assertEqual(view2['world'], 'confirmable')
        # The audit chain still reproduces the old judgment.
        v1_period = pv.versions(w, g)[0]['period']
        self.assertTrue(pv.judge(w, g, v1_period, 0.6))


class StubRng:
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


class VoteApi:
    """Deterministic vote draws: members in yes_members draw 0.1,
    everyone else 0.9, against every score used here (dues cut
    0.395+, stance adoption 0.55), so the yes share is set by
    membership alone."""

    def __init__(self, yes_members):
        self.yes_members = set(yes_members)

    def live(self, actor):
        return True

    def amount(self, w, k):
        return 10 ** 9

    def rng(self, w, key):
        parts = key.split(':')
        return StubRng(0.1 if parts[3] in self.yes_members else 0.9)

    def log(self, *args, **kwargs):
        pass


def make_vote_world(versions_on=True, boundary_on=False):
    w = e.init(42, 44)
    w['social_dynamics_version'] = 1
    se.configure(w)
    stances.configure(w, True)
    if versions_on:
        pv.configure(w, True)
    if boundary_on:
        gb.configure(w, True)
    e.begin(w)
    inst.found(w, '01', 'a', dict(op='organize', kind='mutual_aid',
                                  dues_cents=10), e.log)
    g = w['institutions']['a']
    g['members'] = ['01', '02', '03', '04']
    g['history'] = [dict(period=1, contributors=4, transfers=0,
                         distributed=0, balance=0)]
    return w, g


def adopt_v1(w, g, threshold=0.9):
    # A procedure version adopted at period 10; in force for
    # executions in periods > 10.
    w['period'] = 9
    stances.apply_stance(w, g, {
        'action': 'adopt', 'type': 'procedure',
        'content': {'vote_threshold': threshold}}, 0.5)


def dues_motion(period):
    return dict(field='dues', value=5, actor='02', origin='ordinary',
                period=period, status='pending')


def procedure_motion(period, threshold):
    return dict(field='stance', actor='02', origin='ordinary',
                period=period, status='pending',
                value={'action': 'adopt', 'type': 'procedure',
                       'content': {'vote_threshold': threshold}})


class GovernanceConnection(unittest.TestCase):
    """N12 connection (external audit round 2, finding 2):
    governance.vote judges through procedure_versions.judge when
    a version is in force. Category-A lever check (plan section
    3.6): changing the version's threshold changes real vote
    outcomes; without a version in force the conventional cfg
    judgment is kept exactly."""

    def test_version_threshold_governs_vote(self):
        api = VoteApi({'01', '02', '03'})  # 3/4 support
        w, g = make_vote_world()
        adopt_v1(w, g, 0.9)
        w['period'] = 11
        g['motions'] = [dues_motion(11)]
        gov.vote(w, api, 'a', g)
        # 0.75 clears the cfg threshold (0.5) but not v1's 0.9.
        self.assertEqual(g['motions'][0]['status'], 'rejected')

    def test_same_motion_passes_without_a_version(self):
        api = VoteApi({'01', '02', '03'})
        w, g = make_vote_world()
        w['period'] = 11
        g['motions'] = [dues_motion(11)]
        gov.vote(w, api, 'a', g)
        self.assertEqual(g['motions'][0]['status'], 'passed')

    def test_amendment_judged_under_old_procedure(self):
        api = VoteApi({'01', '02', '03'})  # 0.75 < 0.9: cannot amend
        w, g = make_vote_world()
        adopt_v1(w, g, 0.9)
        w['period'] = 11
        g['motions'] = [procedure_motion(11, 0.3)]
        gov.vote(w, api, 'a', g)
        self.assertEqual(g['motions'][0]['status'], 'rejected')
        self.assertEqual(len(pv.versions(w, g)), 1)

    def test_amendment_adopted_stamps_old_threshold_and_then_governs(self):
        api = VoteApi({'01', '02', '03', '04'})  # unanimous
        w, g = make_vote_world()
        adopt_v1(w, g, 0.9)
        w['period'] = 11
        g['motions'] = [procedure_motion(11, 0.3)]
        gov.vote(w, api, 'a', g)
        self.assertEqual(g['motions'][0]['status'], 'passed')
        rows = pv.versions(w, g)
        self.assertEqual(len(rows), 2)
        # Judged (and stamped) under the old procedure's 0.9.
        self.assertEqual(rows[1]['stamped_threshold'], 0.9)
        # From the next boundary v2 (0.3) is the effective one.
        self.assertEqual(
            pv.effective_procedure(w, g, 13)['vote_threshold'], 0.3)

    def test_amendment_at_boundary_stamps_old_threshold(self):
        api = VoteApi({'01', '02', '03', '04'})
        w, g = make_vote_world(boundary_on=True)
        adopt_v1(w, g, 0.9)
        w['period'] = 11
        g['motions'] = [procedure_motion(11, 0.3)]
        gov.vote(w, api, 'a', g)
        self.assertEqual(g['motions'][0]['status'], 'passed')
        rows = pv.versions(w, g)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]['stamped_threshold'], 0.9)

    def test_no_version_falls_back_to_cfg_not_default(self):
        # The institution's own cfg is at 0.8; with no procedure
        # version in force a 0.75 share is rejected by cfg -- the
        # module default (0.5) must not take over.
        api = VoteApi({'01', '02', '03'})
        w, g = make_vote_world()
        gov.settings(g)['vote_threshold'] = 0.8
        w['period'] = 11
        g['motions'] = [dues_motion(11)]
        gov.vote(w, api, 'a', g)
        self.assertEqual(g['motions'][0]['status'], 'rejected')

    def test_exact_half_share_keeps_conventional_strict_comparison(self):
        api = VoteApi({'01', '02'})  # share exactly 0.5, cfg 0.5
        w, g = make_vote_world()
        w['period'] = 11
        g['motions'] = [dues_motion(11)]
        gov.vote(w, api, 'a', g)
        self.assertEqual(g['motions'][0]['status'], 'rejected')

    def test_exact_half_share_under_equal_threshold_version_is_rejected(self):
        # External review 2026-12-20, finding 3: judge() used >=, so
        # adopting a version whose threshold equals the cfg default
        # (0.5) silently flipped tie outcomes. The comparison is now
        # strict on both paths: share == threshold fails.
        api = VoteApi({'01', '02'})  # share exactly 0.5
        w, g = make_vote_world()
        adopt_v1(w, g, 0.5)
        w['period'] = 11
        g['motions'] = [dues_motion(11)]
        gov.vote(w, api, 'a', g)
        self.assertEqual(g['motions'][0]['status'], 'rejected')

    def test_vote_threshold_motion_invalid_while_version_in_force(self):
        # External review 2026-12-20, finding 5: while a version
        # governs, judgments never read cfg, so a vote_threshold
        # motion could only rewrite the record. It is invalidated
        # instead; the threshold changes by adopting a new version.
        api = VoteApi({'01', '02', '03', '04'})
        w, g = make_vote_world()
        adopt_v1(w, g, 0.9)
        w['period'] = 11
        g['motions'] = [dict(field='vote_threshold', value=0.6,
                             actor='02', origin='ordinary', period=11,
                             status='pending')]
        gov.vote(w, api, 'a', g)
        self.assertEqual(g['motions'][0]['status'], 'invalidated')
        self.assertEqual(gov.settings(g)['vote_threshold'], 0.5)

    def test_vote_threshold_motion_applies_without_a_version(self):
        api = VoteApi({'01', '02', '03', '04'})
        w, g = make_vote_world()
        w['period'] = 11
        g['motions'] = [dict(field='vote_threshold', value=0.6,
                             actor='02', origin='ordinary', period=11,
                             status='pending')]
        gov.vote(w, api, 'a', g)
        self.assertEqual(g['motions'][0]['status'], 'passed')
        self.assertEqual(gov.settings(g)['vote_threshold'], 0.6)

    def test_versions_module_off_keeps_cfg_judgment(self):
        api = VoteApi({'01', '02', '03'})
        w, g = make_vote_world(versions_on=False)
        # A procedure record sitting in the chain while the module is
        # off (e.g. written before the registration entry enforced
        # the type's flag condition, U-27/U-28): apply_stance now
        # refuses to create this state, so the fixture writes the
        # raw record directly.
        chain = g.setdefault('stances', {}).setdefault(
            'procedure', {'versions': []})
        chain['versions'].append(dict(
            version=1, action='adopt', period=10,
            content={'vote_threshold': 0.9}, scope={'kind': 'members'},
            procedure={'vote_threshold': 0.5}))
        w['period'] = 11
        g['motions'] = [dues_motion(11)]
        gov.vote(w, api, 'a', g)
        self.assertEqual(g['motions'][0]['status'], 'passed')


class RegistrationConditions(unittest.TestCase):
    def test_procedure_type_requires_versions_flag(self):
        # U-28: with --stances alone (no procedure_versions), a
        # 'procedure' adoption does not validate, so no formally
        # adopted procedure can sit inert in the chain.
        w, g = make_vote_world(versions_on=False)
        value = dict(action='adopt', type='procedure',
                     content={'vote_threshold': 0.7})
        self.assertFalse(stances.validate_value(w, g, value))
        with self.assertRaises(ValueError):
            stances.apply_stance(w, g, value, 0.5)
        pv.configure(w, True)
        self.assertTrue(stances.validate_value(w, g, value))

    def test_configure_validates_and_updates_capacity(self):
        # U-30: a negative capacity is rejected, and reconfiguring
        # updates the capacity instead of being dropped.
        w, g = make_world()
        with self.assertRaises(ValueError):
            pv.configure(w, True, archive_capacity=-1)
        pv.configure(w, True, archive_capacity=3)
        self.assertEqual(
            w['procedure_versions']['params']['archive_capacity'], 3)
        pv.configure(w, True, archive_capacity=1)
        self.assertEqual(
            w['procedure_versions']['params']['archive_capacity'], 1)

    def test_configure_requires_stances(self):
        # U-29 (module side): the dependency declared in
        # flag_declarations is also enforced at configure time.
        w = e.init(42, 44)
        with self.assertRaises(ValueError):
            pv.configure(w, True)


class FlagOff(unittest.TestCase):
    def test_inert(self):
        w = e.init(42, 44)
        import random
        out = pv.season_end(w, lambda w_, k: random.Random(0), None, None)
        self.assertEqual(out, {})
        self.assertNotIn('procedure_versions', w)


if __name__ == '__main__':
    unittest.main()
