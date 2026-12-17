import copy
import unittest

import decision_records as dr
import engine as e
import governance as gov
import history_base as hb
import institution_archives as ia
import institutions as inst
import precedent as pr
import structural_evolution as se


def archive_world(motions, coefficient=pr.DEFAULT_COEFFICIENT, on=True):
    """A minimal world whose recorded archive holds `motions` for 'a'."""
    g = {'motions': copy.deepcopy(motions), 'history': []}
    w = {'period': 60, 'institutions': {'a': g}}
    hb.configure(w, True)
    if on:
        pr.configure(w, True, coefficient=coefficient)
    ia.record(w)
    return w


def motion(field, value, status, period=1, actor='01'):
    return dict(field=field, value=value, actor=actor, origin='ordinary',
                period=period, status=status,
                resolved=period if status != 'pending' else None)


class FlagTests(unittest.TestCase):
    def test_default_off_and_configure(self):
        w = {}
        self.assertFalse(pr.enabled(w))
        self.assertEqual(pr.coefficient(w), 0.0)
        pr.configure(w, True)
        self.assertTrue(pr.enabled(w))
        self.assertEqual(w['precedent_version'], pr.VERSION)
        self.assertEqual(pr.coefficient(w), pr.DEFAULT_COEFFICIENT)
        pr.configure(w, False)
        self.assertFalse(pr.enabled(w))
        self.assertNotIn('precedent_version', w)
        self.assertNotIn('precedent_coefficient', w)

    def test_configure_rejects_bad_values(self):
        for bad in (1, 'yes', None):
            with self.assertRaises(ValueError):
                pr.configure({}, bad)
        for bad in (-0.1, pr.MAX_COEFFICIENT + 0.01, 'x', True):
            with self.assertRaises(ValueError):
                pr.configure({}, True, coefficient=bad)
        w = {}
        pr.configure(w, True, coefficient=0)
        self.assertEqual(pr.coefficient(w), 0.0)


class AdjustmentTests(unittest.TestCase):
    def test_same_direction_passed_raises(self):
        # Current dues 10; a past rise to 20 passed -> support a new rise.
        w = archive_world([motion('dues', 20, 'passed')])
        adj, refs = pr.adjustment(w, 'a', 'dues', 15, 10)
        self.assertAlmostEqual(adj, pr.DEFAULT_COEFFICIENT)
        self.assertEqual(refs, [hb.motion_ref('a:M1')])
        self.assertEqual(refs[0]['type'], 'precedent')

    def test_same_direction_rejected_lowers(self):
        w = archive_world([motion('dues', 20, 'rejected')])
        adj, _ = pr.adjustment(w, 'a', 'dues', 15, 10)
        self.assertAlmostEqual(adj, -pr.DEFAULT_COEFFICIENT)

    def test_opposite_direction_inverts(self):
        # A past rise passed -> a new cut is opposed by precedent.
        w = archive_world([motion('dues', 20, 'passed')])
        adj, _ = pr.adjustment(w, 'a', 'dues', 5, 10)
        self.assertAlmostEqual(adj, -pr.DEFAULT_COEFFICIENT)
        # ... and a past rise rejected supports the cut.
        w = archive_world([motion('dues', 20, 'rejected')])
        adj, _ = pr.adjustment(w, 'a', 'dues', 5, 10)
        self.assertAlmostEqual(adj, pr.DEFAULT_COEFFICIENT)

    def test_shuffle_control_flips_the_correction(self):
        rows = [motion('dues', 20, 'passed'), motion('dues', 30, 'passed')]
        base, _ = pr.adjustment(archive_world(rows), 'a', 'dues', 15, 10)
        shuffled = [dict(r, status='rejected') for r in rows]
        flipped, _ = pr.adjustment(archive_world(shuffled), 'a', 'dues', 15, 10)
        self.assertAlmostEqual(base, pr.DEFAULT_COEFFICIENT)
        self.assertAlmostEqual(flipped, -base)
        self.assertNotEqual(base, flipped)

    def test_bounded_and_averaged(self):
        rows = [motion('dues', 20, 'passed'), motion('dues', 30, 'rejected'),
                motion('dues', 40, 'passed')]
        adj, refs = pr.adjustment(archive_world(rows), 'a', 'dues', 15, 10)
        self.assertAlmostEqual(adj, pr.DEFAULT_COEFFICIENT / 3)
        self.assertLessEqual(abs(adj), pr.DEFAULT_COEFFICIENT)
        self.assertEqual(len(refs), 3)

    def test_coefficient_zero_is_neutral(self):
        w = archive_world([motion('dues', 20, 'passed')], coefficient=0)
        adj, refs = pr.adjustment(w, 'a', 'dues', 15, 10)
        self.assertEqual(adj, 0.0)
        # The read itself is still recorded (record layer only).
        self.assertEqual(refs, [hb.motion_ref('a:M1')])

    def test_flag_off_reads_nothing(self):
        w = archive_world([motion('dues', 20, 'passed')], on=False)
        self.assertEqual(pr.adjustment(w, 'a', 'dues', 15, 10), (0.0, []))

    def test_no_archive_no_precedent(self):
        w = {'period': 60}
        pr.configure(w, True)
        self.assertEqual(pr.adjustment(w, 'a', 'dues', 15, 10), (0.0, []))

    def test_scope_filters(self):
        rows = [motion('dues', 20, 'passed'),
                motion('join_trust', 0.7, 'passed'),      # other field
                motion('dues', 25, 'pending'),            # unresolved
                motion('dues', 10, 'passed')]             # at current value
        w = archive_world(rows)
        # Another institution's archive is never read.
        self.assertEqual(pr.adjustment(w, 'zzz', 'dues', 15, 10), (0.0, []))
        adj, refs = pr.adjustment(w, 'a', 'dues', 15, 10)
        self.assertAlmostEqual(adj, pr.DEFAULT_COEFFICIENT)
        self.assertEqual(refs, [hb.motion_ref('a:M1')])

    def test_categorical_fields(self):
        w = archive_world([motion('mandate', 'research_pool', 'passed')])
        # Same value as the precedent -> same direction.
        adj, _ = pr.adjustment(w, 'a', 'mandate', 'research_pool', 'mutual_aid')
        self.assertAlmostEqual(adj, pr.DEFAULT_COEFFICIENT)
        # A different value is the opposite direction.
        adj, _ = pr.adjustment(w, 'a', 'mandate', 'learn', 'mutual_aid')
        self.assertAlmostEqual(adj, -pr.DEFAULT_COEFFICIENT)

    def test_current_motion_excluded(self):
        w = archive_world([motion('dues', 20, 'passed')])
        adj, refs = pr.adjustment(w, 'a', 'dues', 15, 10,
                                  exclude_mid='a:M1')
        self.assertEqual((adj, refs), (0.0, []))


class StubRng:
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


class StubApi:
    """Deterministic vote driver: every member draws the same value."""

    def __init__(self, draw=0.6):
        self.draw = draw

    def live(self, actor):
        return True

    def amount(self, w, k):
        return 10 ** 9

    def rng(self, w, key):
        return StubRng(self.draw)

    def log(self, *args, **kwargs):
        pass


def make_world(precedent_on, coefficient=pr.MAX_COEFFICIENT):
    w = e.init(42, 44)
    w['social_dynamics_version'] = 1
    se.configure(w)
    hb.configure(w, True)
    if precedent_on:
        pr.configure(w, True, coefficient=coefficient)
    e.begin(w)
    inst.found(w, '01', 'a', dict(op='organize', kind='mutual_aid',
                                  dues_cents=10), e.log)
    g = w['institutions']['a']
    g['members'] = ['01', '02', '03']
    g['history'] = [dict(period=1, contributors=3, transfers=0,
                         distributed=0, balance=0)]
    # One old precedent: a dues rise to 20, passed in period 1.
    g['motions'] = [motion('dues', 20, 'passed', period=1, actor='02')]
    ia.record(w)
    return w, g


def drive_cut(w, g, api):
    """Propose a dues cut (20 -> 5 against current 10) and vote on it."""
    w['period'] = 50
    assert gov.propose(w, api, '01', 'a', 'dues', 5, 'ordinary')
    w['period'] += 1
    gov.vote(w, api, 'a', g)
    return g['motions'][-1]


class VoteIntegrationTests(unittest.TestCase):
    def test_precedent_changes_the_vote(self):
        # Base score for a dues cut is .68; the stub draw .6 passes it.
        # The passed rise precedent opposes the cut: at the maximum
        # coefficient the score drops to .43 and the motion fails.
        api = StubApi(0.6)
        w_off, g_off = make_world(False)
        self.assertEqual(drive_cut(w_off, g_off, api)['status'], 'passed')
        w_on, g_on = make_world(True)
        self.assertEqual(drive_cut(w_on, g_on, api)['status'], 'rejected')

    def test_coefficient_zero_matches_flag_off(self):
        api = StubApi(0.6)
        w_off, g_off = make_world(False)
        off = drive_cut(w_off, g_off, api)
        w_zero, g_zero = make_world(True, coefficient=0)
        zero = drive_cut(w_zero, g_zero, api)
        self.assertEqual(off['status'], zero['status'])
        self.assertEqual(off['yes'], zero['yes'])
        self.assertEqual(off['no'], zero['no'])

    def test_old_precedent_ref_recorded_on_decision(self):
        api = StubApi(0.6)
        w, g = make_world(True)
        decided = drive_cut(w, g, api)
        self.assertEqual(decided['status'], 'rejected')
        # The new motion is a:M2; its only precedent ref points at the
        # period-1 motion, more than 40 periods before the decision.
        refs = hb.motion_refs(w, 'a:M2')
        self.assertEqual(refs, [hb.motion_ref('a:M1')])
        rows = dr.for_motion(w, 'a:M2')
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['refs'], refs)
        self.assertGreater(rows[0]['period'] - 1, 40)
        self.assertEqual(hb.check_refs(w, refs, rows[0]['period']), [])

    def test_flag_off_records_no_precedent_ref(self):
        api = StubApi(0.6)
        w, g = make_world(False)
        drive_cut(w, g, api)
        self.assertEqual(hb.motion_refs(w, 'a:M2'), [])


if __name__ == '__main__':
    unittest.main()
