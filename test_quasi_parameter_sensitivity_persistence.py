"""Sensitivity and persistence of the state-held convention values
(2026-12-28).

The fifteen values moved into world state by N-6 units 2-4 and the
official-hypothesis review interval (stance proposal conventions,
constraint tool conventions, dissonance params, official hypothesis
conventions) are checked here for the parts the unit tests did not
cover: the dissonance thresholds governing detection, and changed
values plus their quasi_parameter_history surviving a save/load
round trip, a configure-on-resume pass, and a run fork (branch),
while a warm-up graft does not carry them. Sensitivity of the
other fourteen values is covered by the unit tests of each unit
(test_stance_proposal_conventions, test_constraint_tool_conventions,
test_official_hypothesis_conventions).
"""
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import constraint_tools as ct
import dissonance as dis
import engine as e
import learning
import official_hypothesis as oh
import quasi_parameters as qp
import run
import stance_proposals as sp
import stances
import warmup
from test_dissonance import FixedApi, adopt, make_world, member_store
from test_warmup_graft import worlds as graft_worlds

changed_stance = {'cooldown': 7, 'probability': 0.25,
                  'duplicate_window': 11, 'min_sharers': 3,
                  'max_evidence_refs': 5}
changed_tool = {'motion_fee_amount': 25, 'motion_fee_min_motions': 6,
                'motion_fee_window': 9, 'review_cycle_seasons': 12,
                'review_cycle_min_age': 13,
                'review_enforcement_count': 3, 'review_cooldown': 2}
changed_dissonance = {'rel_theta': 0.25, 'min_weight': 7.5}
changed_official = {'review_cooldown': 9}
names = ('stance_proposal_conventions', 'constraint_tool_conventions',
         'dissonance_params', 'official_hypothesis_conventions')


def changed_world():
    w = {'period': 50}
    stances.configure(w, True)
    learning.configure(w, True)
    sp.configure(w, True)
    ct.configure(w, True)
    dis.configure(w, True)
    oh.configure(w)
    qp.record(w)
    w['stance_proposal_conventions'].update(changed_stance)
    w['constraint_tools']['conventions'].update(changed_tool)
    w['dissonance']['params'].update(changed_dissonance)
    w['official_hypothesis_conventions'].update(changed_official)
    w['period'] += 1
    qp.record(w)
    return w


def assert_changed(test, w):
    test.assertEqual(w['stance_proposal_conventions'], changed_stance)
    test.assertEqual(w['constraint_tools']['conventions'], changed_tool)
    test.assertEqual(w['dissonance']['params'], changed_dissonance)
    test.assertEqual(w['official_hypothesis_conventions'],
                     changed_official)
    for name in names:
        history = qp.history(w, name)
        test.assertEqual(len(history), 2, name)
        changes = qp.changes(w, name)
        test.assertEqual(len(changes), 1, name)
    test.assertEqual(qp.changes(w, 'stance_proposal_conventions')[0][2],
                     changed_stance)
    test.assertEqual(qp.changes(w, 'constraint_tool_conventions')[0][2],
                     changed_tool)
    test.assertEqual(qp.changes(w, 'dissonance_params')[0][2],
                     changed_dissonance)
    test.assertEqual(
        qp.changes(w, 'official_hypothesis_conventions')[0][2],
        changed_official)


class DissonanceThresholds(unittest.TestCase):
    def test_thresholds_from_state_govern_detection(self):
        w, g = make_world()
        adopt(w, g, FixedApi())
        store = member_store(w)
        self.assertIsNotNone(dis.detect(w, g, 'a', store, '02'))
        w['dissonance']['params']['min_weight'] = float('inf')
        self.assertIsNone(dis.detect(w, g, 'a', store, '02'))
        w['dissonance']['params']['min_weight'] = dis.DEFAULTS[
            'min_weight']
        w['dissonance']['params']['rel_theta'] = float('inf')
        self.assertIsNone(dis.detect(w, g, 'a', store, '02'))
        w['dissonance']['params']['rel_theta'] = dis.DEFAULTS[
            'rel_theta']
        self.assertIsNotNone(dis.detect(w, g, 'a', store, '02'))


class Persistence(unittest.TestCase):
    def test_save_load_and_resume_configure_keep_changed_values(self):
        w = changed_world()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'world.json'
            e.save(path, w)
            loaded = e.load(path)
        assert_changed(self, loaded)
        self.assertEqual(loaded['quasi_parameter_history'],
                         w['quasi_parameter_history'])
        # The configure pass a resumed run performs must not reset
        # changed values back to the seeded defaults.
        sp.configure(loaded, True)
        ct.configure(loaded, True)
        dis.configure(loaded, True)
        oh.configure(loaded)
        assert_changed(self, loaded)

    def test_fork_branch_carries_values_and_history(self):
        w = changed_world()
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'source'
            season = source / 'season-000051-x'
            season.mkdir(parents=True)
            e.save(season / 'world.json', w)
            (source / 'LATEST').write_text('season-000051-x')
            dest = Path(temp) / 'branch'
            run.fork(source, dest)
            branched = e.load(dest / 'season-000051-x' / 'world.json')
            assert_changed(self, branched)
            self.assertEqual(branched['quasi_parameter_history'],
                             w['quasi_parameter_history'])
            # Editing the branch checkpoint leaves the source as it was.
            branched['stance_proposal_conventions']['cooldown'] = 99
            e.save(dest / 'season-000051-x' / 'world.json', branched)
            reloaded = e.load(season / 'world.json')
            assert_changed(self, reloaded)

    def test_warmup_graft_does_not_carry_values_or_history(self):
        # Known boundary, recorded in each unit's notes: graft carries
        # institutions and ordinary norms only, so changed convention
        # values and their history restart from the seeded defaults
        # in the real world. This test pins that behaviour so a
        # future change to it is a visible decision.
        real, warm = graft_worlds()
        warm['stance_proposal_conventions'] = deepcopy(changed_stance)
        warm['constraint_tools'] = {'conventions': deepcopy(changed_tool)}
        warm['dissonance'] = {'params': deepcopy(changed_dissonance)}
        warm['official_hypothesis_conventions'] = deepcopy(
            changed_official)
        warm['quasi_parameter_history'] = {'51': {
            'stance_proposal_conventions': deepcopy(changed_stance)}}
        warmup.graft(real, warm)
        for key in ('stance_proposal_conventions', 'constraint_tools',
                    'dissonance', 'official_hypothesis_conventions',
                    'quasi_parameter_history'):
            self.assertNotIn(key, real)


if __name__ == '__main__':
    unittest.main()
