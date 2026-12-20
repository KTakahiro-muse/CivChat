"""Short causal-connection intervention tests (2026-12-20, plan
section 4 unit "short-term causal connection test").

The M1 and M2 readout units each proved the lever at the entry
point (one observe() / one ingest()). This unit checks that the
connection is causal over a multi-period trajectory: replicate a
world, rewrite only the trait row in one copy, drive both copies
through the same event stream and the same season-end processing
for several periods, and compare the recorded trajectory.

Interventions (start declaration section 1):
  - M1: one label (joy) of the bearer's M1 row set to 0.01 / 0.99;
  - M2: one label (joy) of the bearer's M2 row set to all -1 / +1
    (joy is the label the birth context actually draws; anger is
    not in that palette, so an anger intervention could not show
    an effect in this drive by construction);
  - combined: both at once.

"Causally effective" (declaration section 1.4) means, in this
unit's scope: with the matching readout switch on, the trajectory
diverges in the intervened direction and the divergence is still
present after season-end processing; with the switch off (or the
other switch on alone, or emotion_evolution off) the same rewrite
leaves every period's signature identical. No long run and no
effect-size claim: existence and persistence of the causal path
only.
"""
import copy
import random
import unittest

import affect_dynamics as d
import emotion_evolution as ee
import emotions
import engine as e

PERIODS = 3
EVENTS_PER_PERIOD = 120
LABEL = '喜び'


def fake_rng(w, key):
    return random.Random(f"{w['seed']}:{key}")


def make_world(m1_readout=False, m2_readout=False, evolution=True):
    w = e.init(42, 44)
    w['emotion_version'] = 1
    emotions.initialize(w)
    if evolution:
        ee.configure(w, True, transmission_rate=0.3,
                     m1_readout=m1_readout, m2_readout=m2_readout)
    return w


def person(w):
    return next(k for k, a in w['actors'].items()
                if a['type'] == 'person')


def base_world(**kw):
    """One world whose bearer carries a neutral trait row (M1 all
    0.5, M2 the species vectors as ensure_row creates them)."""
    w = make_world(**kw)
    k = person(w)
    row = ee.ensure_row(w, k, fake_rng)
    for label in emotions.ALL:
        row['m1'][label] = 0.5
    return w, k


def apply_m1(w, k, level):
    w['emotion_evolution']['traits'][k]['m1'][LABEL] = level


def apply_m2(w, k, sign):
    w['emotion_evolution']['traits'][k]['m2'][LABEL] = [sign] * 7


def run_trajectory(w, k, periods=PERIODS):
    """Drive the bearer through identical event streams, with the
    production season-end processing between periods, and record
    one signature per period: the emotion rows drawn, the affect
    state, and the decision snapshot."""
    trajectory = []
    for _ in range(periods):
        start = len(w['emotion_records'].get(k, []))
        for _ in range(EVENTS_PER_PERIOD):
            e.log(w, 'birth', actor=k)
        rows = w['emotion_records'].get(k, [])[start:]
        trajectory.append((
            tuple((r['emotion'], r['disposition_weight'],
                   r['intensity']) for r in rows),
            tuple(round(d.snapshot(w, k)[dim], 6) for dim in d.DIMS),
            tuple(round(d.decision_snapshot(w, k)[dim], 6)
                  for dim in d.DIMS),
        ))
        ee.season_end(w, e.rng, e.log, e)
        w['period'] += 1
    return trajectory


def joy_share(period_rows):
    return (sum(1 for r in period_rows if r[0] == LABEL)
            / len(period_rows))


def pair(m1_readout=False, m2_readout=False, intervene=()):
    """Replicated worlds: a control and a treated copy that differ
    only in the trait-row rewrite named by `intervene`."""
    w, k = base_world(m1_readout=m1_readout, m2_readout=m2_readout)
    control = copy.deepcopy(w)
    treated = copy.deepcopy(w)
    for kind, value in intervene:
        if kind == 'm1':
            apply_m1(treated, k, value)
        else:
            apply_m2(treated, k, value)
    return k, control, treated


class M1CausalTrajectory(unittest.TestCase):
    def test_on_diverges_in_generation_and_persists(self):
        k, low, high = pair(m1_readout=True,
                            intervene=[('m1', 0.99)])
        # pair() treats `high` only; build the low twin explicitly.
        apply_m1(low, k, 0.01)
        traj_low = run_trajectory(low, k)
        traj_high = run_trajectory(high, k)
        for period, (pl, ph) in enumerate(zip(traj_low, traj_high)):
            self.assertNotEqual(pl, ph, f'period {period + 1}')
            self.assertGreater(joy_share(ph[0]),
                                 joy_share(pl[0]) + 0.1,
                                 f'period {period + 1}')
            for r in ph[0]:
                if r[0] == LABEL:
                    self.assertEqual(r[1], 0.99)
            for r in pl[0]:
                if r[0] == LABEL:
                    self.assertEqual(r[1], 0.01)

    def test_off_is_inert_over_all_periods(self):
        k, control, treated = pair(intervene=[('m1', 0.99)])
        apply_m1(control, k, 0.01)
        self.assertEqual(run_trajectory(control, k),
                         run_trajectory(treated, k))

    def test_m2_switch_alone_does_not_open_the_m1_path(self):
        k, control, treated = pair(m2_readout=True,
                                   intervene=[('m1', 0.99)])
        apply_m1(control, k, 0.01)
        self.assertEqual(run_trajectory(control, k),
                         run_trajectory(treated, k))

    def test_evolution_off_is_inert(self):
        w, k = base_world()
        apply_m1(w, k, 0.99)
        traj_row = run_trajectory(w, k)
        bare = make_world(evolution=False)
        self.assertEqual(traj_row,
                         run_trajectory(bare, person(bare)))


class M2CausalTrajectory(unittest.TestCase):
    def test_on_diverges_in_state_and_persists(self):
        k, low, high = pair(m2_readout=True,
                            intervene=[('m2', 1.0)])
        apply_m2(low, k, -1.0)
        traj_low = run_trajectory(low, k)
        traj_high = run_trajectory(high, k)
        for period, (pl, ph) in enumerate(zip(traj_low, traj_high)):
            # Generation is untouched by the M2 path: the drawn
            # rows are identical; the state is not.
            self.assertEqual(pl[0], ph[0], f'period {period + 1}')
            self.assertNotEqual(pl[1], ph[1], f'period {period + 1}')
            self.assertNotEqual(pl[2], ph[2], f'period {period + 1}')
            self.assertGreater(sum(ph[1]), sum(pl[1]),
                               f'period {period + 1}')

    def test_off_is_inert_over_all_periods(self):
        k, control, treated = pair(intervene=[('m2', 1.0)])
        apply_m2(control, k, -1.0)
        self.assertEqual(run_trajectory(control, k),
                         run_trajectory(treated, k))

    def test_m1_switch_alone_does_not_open_the_m2_path(self):
        k, control, treated = pair(m1_readout=True,
                                   intervene=[('m2', 1.0)])
        apply_m2(control, k, -1.0)
        self.assertEqual(run_trajectory(control, k),
                         run_trajectory(treated, k))

    def test_evolution_off_is_inert(self):
        w, k = base_world()
        apply_m2(w, k, 1.0)
        traj_row = run_trajectory(w, k)
        bare = make_world(evolution=False)
        self.assertEqual(traj_row,
                         run_trajectory(bare, person(bare)))


class CombinedCausalTrajectory(unittest.TestCase):
    def test_both_on_moves_generation_and_state(self):
        k, control, treated = pair(
            m1_readout=True, m2_readout=True,
            intervene=[('m1', 0.99), ('m2', 1.0)])
        apply_m1(control, k, 0.01)
        apply_m2(control, k, -1.0)
        traj_control = run_trajectory(control, k)
        traj_treated = run_trajectory(treated, k)
        for period, (pc, pt) in enumerate(zip(traj_control,
                                              traj_treated)):
            self.assertNotEqual(pc[0], pt[0], f'period {period + 1}')
            self.assertGreater(joy_share(pt[0]),
                               joy_share(pc[0]) + 0.1,
                               f'period {period + 1}')
            self.assertNotEqual(pc[1], pt[1], f'period {period + 1}')
            self.assertNotEqual(pc[2], pt[2], f'period {period + 1}')

    def test_both_off_is_inert(self):
        k, control, treated = pair(
            intervene=[('m1', 0.99), ('m2', 1.0)])
        self.assertEqual(run_trajectory(control, k),
                         run_trajectory(treated, k))


if __name__ == '__main__':
    unittest.main()
