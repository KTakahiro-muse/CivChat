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


class FlagOff(unittest.TestCase):
    def test_inert(self):
        w = e.init(42, 44)
        import random
        out = pv.season_end(w, lambda w_, k: random.Random(0), None, None)
        self.assertEqual(out, {})
        self.assertNotIn('procedure_versions', w)


if __name__ == '__main__':
    unittest.main()
