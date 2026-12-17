"""T3 (D3 execution boundary) tests for governance.vote.

Acceptance (plan section 1.9, unit T3): two motions pending in the
same vote round are both judged under the pre-change threshold; with
the flag off the trajectory is the pre-T3 one (golden equality is
checked separately via tools/flag_baseline).
"""
import copy
import unittest

import engine as e
import governance as gov
import governance_boundary as gb
import institutions as inst
import structural_evolution as se


def motion(field, value, period=1, actor='01'):
    return dict(field=field, value=value, actor=actor, origin='ordinary',
                period=period, status='pending')


class StubRng:
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


class StubApi:
    """Per-key deterministic draws for governance votes.

    A vote_threshold motion is unanimous (draw 0). Any other motion is
    supported by members 01-03 and opposed by 04 (draws 0.1 / 0.9
    against scores in (0.1, 0.9)), giving a 3/4 yes fraction: above
    the old 0.5 threshold, below a raised 0.8 threshold.
    """

    def __init__(self):
        self.keys = []

    def live(self, actor):
        return True

    def amount(self, w, k):
        return 10 ** 9

    def rng(self, w, key):
        self.keys.append(key)
        parts = key.split(':')
        field, member = parts[4], parts[3]
        if field == 'vote_threshold':
            return StubRng(0.0)
        return StubRng(0.9 if member == '04' else 0.1)

    def log(self, *args, **kwargs):
        pass


def make_world(boundary_on):
    w = e.init(42, 44)
    w['social_dynamics_version'] = 1
    se.configure(w)
    if boundary_on:
        gb.configure(w, True)
    e.begin(w)
    inst.found(w, '01', 'a', dict(op='organize', kind='mutual_aid',
                                  dues_cents=10), e.log)
    g = w['institutions']['a']
    g['members'] = ['01', '02', '03', '04']
    g['history'] = [dict(period=1, contributors=4, transfers=0,
                         distributed=0, balance=0)]
    # Two motions pending in the same round: first raise the vote
    # threshold 0.5 -> 0.8, then cut dues 10 -> 5 with 3/4 support.
    g['motions'] = [motion('vote_threshold', 0.8),
                    motion('dues', 5, actor='02')]
    w['period'] = 50
    return w, g


class FlagTests(unittest.TestCase):
    def test_default_off_and_configure(self):
        w = {}
        self.assertFalse(gb.enabled(w))
        gb.configure(w, True)
        self.assertTrue(gb.enabled(w))
        self.assertEqual(w['governance_boundary_version'], gb.VERSION)
        gb.configure(w, False)
        self.assertFalse(gb.enabled(w))
        self.assertNotIn('governance_boundary_version', w)

    def test_configure_rejects_non_bool(self):
        for bad in (1, 'yes', None):
            with self.assertRaises(ValueError):
                gb.configure({}, bad)


class BoundaryVoteTests(unittest.TestCase):
    def test_both_motions_judged_under_old_threshold(self):
        # Acceptance test: the dues motion's 3/4 yes fraction passes
        # under the old threshold 0.5 even though the threshold motion
        # (decided earlier in the same round) raises it to 0.8.
        api = StubApi()
        w, g = make_world(True)
        gov.vote(w, api, 'a', g)
        first, second = g['motions']
        self.assertEqual(first['status'], 'passed')
        self.assertEqual(second['status'], 'passed')
        self.assertEqual((second['yes'], second['no']), (3, 1))

    def test_flag_off_keeps_immediate_application(self):
        # Pre-T3 behaviour, kept for the flag-off golden: the raised
        # threshold applies at once and the dues motion is rejected.
        api = StubApi()
        w, g = make_world(False)
        gov.vote(w, api, 'a', g)
        first, second = g['motions']
        self.assertEqual(first['status'], 'passed')
        self.assertEqual(second['status'], 'rejected')
        self.assertEqual(gov.settings(g)['vote_threshold'], 0.8)
        self.assertEqual(g['dues'], 10)
        self.assertNotIn('rule_versions', g)

    def test_changes_applied_together_at_boundary(self):
        api = StubApi()
        w, g = make_world(True)
        gov.vote(w, api, 'a', g)
        cfg = gov.settings(g)
        self.assertEqual(cfg['vote_threshold'], 0.8)
        self.assertEqual(cfg['dues'], 5)
        self.assertEqual(g['dues'], 5)

    def test_version_is_append_only_and_immutable(self):
        api = StubApi()
        w, g = make_world(True)
        gov.vote(w, api, 'a', g)
        versions = g['rule_versions']
        self.assertEqual(len(versions), 1)
        entry = versions[0]
        self.assertEqual(entry['version'], 1)
        self.assertEqual(entry['period'], 51)
        self.assertEqual(entry['changes'], [
            dict(field='vote_threshold', old=0.5, new=0.8),
            dict(field='dues', old=10, new=5)])
        self.assertEqual(entry['settings']['vote_threshold'], 0.8)
        self.assertEqual(entry['settings']['dues'], 5)
        snapshot = copy.deepcopy(entry)
        # A later round appends version 2 and must not rewrite v1.
        # (The new threshold 0.8 is in force now, so this motion is
        # the unanimous vote_threshold form.)
        g['motions'] = [motion('vote_threshold', 0.5, period=51, actor='02')]
        w['period'] = 51
        gov.vote(w, StubApi(), 'a', g)
        self.assertEqual(len(g['rule_versions']), 2)
        self.assertEqual(g['rule_versions'][0], snapshot)
        self.assertEqual(g['rule_versions'][1]['version'], 2)
        self.assertEqual(g['rule_versions'][1]['changes'],
                         [dict(field='vote_threshold', old=0.8, new=0.5)])

    def test_no_pass_no_version(self):
        api = StubApi()
        w, g = make_world(True)
        g['motions'] = [motion('dues', 5, actor='02')]
        # Make the only motion fail: everyone draws above the score.
        api.rng = lambda w_, key: StubRng(0.99)
        gov.vote(w, api, 'a', g)
        self.assertEqual(g['motions'][0]['status'], 'rejected')
        self.assertNotIn('rule_versions', g)

    def test_rng_consumption_identical_on_and_off(self):
        api_on, api_off = StubApi(), StubApi()
        w_on, g_on = make_world(True)
        gov.vote(w_on, api_on, 'a', g_on)
        w_off, g_off = make_world(False)
        gov.vote(w_off, api_off, 'a', g_off)
        self.assertEqual(api_on.keys, api_off.keys)


if __name__ == '__main__':
    unittest.main()
