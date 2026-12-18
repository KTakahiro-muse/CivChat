"""L1-experience (provisional) tests.

Formation: rule outcomes recorded with their parties enter the
parties' experience fields -- votes from the symmetric decision
records, dissolution/merger for the members of the closing period,
archive loss for the institution's members, teacher loss for the
receivers of a deceased teacher's hypotheses. Sources whose layer
is off contribute nothing. The disposition readout is bounded.
Flag-off equality is checked via tools/flag_baseline (new
'rule_experience' configuration).
"""
import random
import unittest

import decision_records
import engine as e
import history_base
import institutions as inst
import learning
import rule_experience as rx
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
    learning.configure(w, True)
    history_base.configure(w, True)
    rx.configure(w, True)
    e.begin(w)
    inst.found(w, '01', 'a', dict(op='organize', kind='mutual_aid',
                                  dues_cents=10), e.log)
    g = w['institutions']['a']
    g['members'] = ['01', '02', '03']
    w['period'] = 30
    return w, g


def record_vote(w, passed=True):
    period = w['period'] + 1
    motion = {'actor': '01', 'field': 'dues', 'value': 20}
    decision_records.record_vote(w, 'a', 'motion:a:0', motion,
                                 ['01', '02', '03'], [True, True, False],
                                 passed, period)


class Formation(unittest.TestCase):
    def test_vote_experience_for_all_parties(self):
        w, _g = make_world()
        record_vote(w, passed=True)
        out = rx.formation_sweep(w, fake_rng, FakeLog(), Api())
        self.assertEqual(out['votes'], 3)
        proposer = rx.experience_of(w, '01')
        self.assertEqual(proposer[0]['kind'], 'vote')
        self.assertEqual(proposer[0]['detail']['stance'], 'propose')
        self.assertTrue(proposer[0]['detail']['adopted'])
        opponent = rx.experience_of(w, '03')
        self.assertEqual(opponent[0]['detail']['stance'], 'oppose')
        self.assertFalse(opponent[0]['detail']['adopted'])
        # A second sweep does not duplicate the experience.
        out2 = rx.formation_sweep(w, fake_rng, FakeLog(), Api())
        self.assertEqual(out2['votes'], 0)
        self.assertEqual(len(rx.experience_of(w, '01')), 1)

    def test_disposition_readout(self):
        w, _g = make_world()
        record_vote(w, passed=True)
        rx.formation_sweep(w, fake_rng, FakeLog(), Api())
        d = rx.disposition(w, '01')
        self.assertEqual(d['counts'], {'vote': 1})
        self.assertEqual(d['adopted_share'], 1.0)
        self.assertEqual(d['proposal_rate'], 0.75)
        empty = rx.disposition(w, '99')
        self.assertIsNone(empty['adopted_share'])

    def test_lifecycle_experience(self):
        w, g = make_world()
        g['status'] = 'dissolved'
        g['closed'] = w['period'] + 1
        g['close_reason'] = 'no_contributors'
        out = rx.formation_sweep(w, fake_rng, FakeLog(), Api())
        self.assertEqual(out['lifecycle'], 3)
        self.assertEqual(rx.experience_of(w, '02')[0]['kind'], 'dissolved')

    def test_loss_experiences(self):
        w, g = make_world()
        store = learning.get_store(w, '02', 'person', fake_rng)
        store['hypotheses']['h1'] = {
            'hyp_id': 'h1', 'holder_id': '02', 'domain_key': 'd',
            'form': [0, 1], 'status': 'held', 'origin': 'taught',
            'taught_from': '09', 'evidence_refs': []}
        w['history_loss_log'] = [
            {'kind': 'archive_lost', 'holder_kind': 'institution',
             'holder': 'a'},
            {'kind': 'belief_lost', 'holder_kind': 'person',
             'holder': '09', 'hypotheses': []}]
        out = rx.formation_sweep(w, fake_rng, FakeLog(), Api())
        self.assertEqual(out['losses'], 4)  # 3 archive + 1 teacher
        kinds = [e['kind'] for e in rx.experience_of(w, '02')]
        self.assertIn('archive_lost', kinds)
        self.assertIn('teacher_lost', kinds)


class FlagOff(unittest.TestCase):
    def test_inert(self):
        w = e.init(42, 44)
        self.assertEqual(rx.season_end(w, fake_rng, FakeLog(), Api()), {})
        self.assertNotIn('rule_experience', w)


if __name__ == '__main__':
    unittest.main()
