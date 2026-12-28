"""Observation-independence differential check (2026-12-28).

Same initial world and same seed; only the observation target or the
recording granularity changes. For each pair this checks three
fingerprints: the world state (record-owned keys removed), the RNG
state (seed, rng_streams, event_seq), and the in-world event sequence
(record-only annotation fields removed), plus the per-period
trajectory digest so a transient divergence cannot hide.

Scope: the six flags declared species 'iii' (record/observation
layers) in flag_declarations -- observe-count, observe-log,
history-records, econ-records, axiom-records, world-records -- and
the two tracked_invariance toggles (affect snapshots, interaction
metrics). Layers that simulation code reads back (precedent,
governance boundary, history loss, stances, media, ...) are not
observation-only and are out of scope here.
"""

import copy
import json
import unittest

import axiom_records
import econ_records
import engine
import history_base
import media
import observation
import run_compare
import stances
import tracked_invariance
import world_records

seed = 40001          # obs-2026-12-28-s0
seed2 = 40002         # obs-2026-12-28-s1
actors = 60
periods = 8           # 2 years

axiom_keys = ('axiom_records', 'axiom_record_version')
event_annotations = ('source_layer', 'pool_units_before',
                     'pool_units_after', 'observed')


def stripped(world, exclude):
    """Deep copy with record-owned keys and event annotations removed."""
    w = copy.deepcopy(world)
    for key in exclude:
        w.pop(key, None)
    for event in w.get('events', []):
        for field in event_annotations:
            event.pop(field, None)
    return w


def rng_fingerprint(world):
    return run_compare.digest({
        'seed': world.get('seed'),
        'rng_streams': world.get('rng_streams'),
        'event_seq': world.get('event_seq'),
        'serial': world.get('serial'),
    })


def run(configure=None, seed=seed, log_mode='full', exclude=()):
    w = engine.init(seed, actors=actors, log_mode=log_mode)
    if configure is not None:
        configure(w)
    trajectory = []
    for _ in range(periods):
        engine.step(w)
        trajectory.append(run_compare.digest(stripped(w, exclude)))
    return w, trajectory


def report(name, a, b, exclude, traj_a, traj_b):
    sa, sb = stripped(a, exclude), stripped(b, exclude)
    events = run_compare.compare_events(sa.get('events', []),
                                        sb.get('events', []))
    first_traj = next((i for i, (x, y) in
                       enumerate(zip(traj_a, traj_b)) if x != y), None)
    return {
        'case': name,
        'world_digest_a': run_compare.digest(sa),
        'world_digest_b': run_compare.digest(sb),
        'world_first_diff': run_compare.first_world_diff(sa, sb),
        'rng_a': rng_fingerprint(a),
        'rng_b': rng_fingerprint(b),
        'events_equal': events['equal'],
        'events_count_a': events['count_a'],
        'events_count_b': events['count_b'],
        'events_first_diff': events['first_diff'],
        'trajectory_first_diff_index': first_traj,
        'excluded_keys': sorted(exclude),
    }


class ObservationIndependence(unittest.TestCase):
    def assert_pair(self, name, configure_b, exclude, engaged,
                    seed=seed, configure_a=None):
        a, traj_a = run(configure_a, seed=seed, exclude=exclude)
        b, traj_b = run(configure_b, seed=seed, exclude=exclude)
        rep = report(name, a, b, exclude, traj_a, traj_b)
        print('OBS-INDEP ' + json.dumps(rep, ensure_ascii=False))
        self.assertTrue(engaged(b), f'{name}: layer never engaged: {rep}')
        self.assertEqual(rep['world_digest_a'], rep['world_digest_b'], rep)
        self.assertEqual(rep['rng_a'], rep['rng_b'], rep)
        self.assertTrue(rep['events_equal'], rep)
        self.assertIsNone(rep['trajectory_first_diff_index'], rep)
        return a, b

    def test_history_records(self):
        self.assert_pair(
            'history_records',
            lambda w: history_base.configure(w, True),
            history_base.RECORD_KEYS,
            lambda w: history_base.enabled(w))

    def test_econ_records(self):
        self.assert_pair(
            'econ_records',
            lambda w: econ_records.configure(w, True),
            econ_records.RECORD_KEYS,
            lambda w: bool(w.get('econ_exchanges')))

    def test_axiom_records(self):
        self.assert_pair(
            'axiom_records',
            lambda w: axiom_records.configure(w, True),
            axiom_keys,
            lambda w: bool(w.get('axiom_records', {}).get('choice_pairs')))

    def test_world_records(self):
        def configure(w):
            history_base.configure(w, True)
            econ_records.configure(w, True)
            world_records.configure(w, True)
        exclude = tuple(dict.fromkeys(
            history_base.RECORD_KEYS + econ_records.RECORD_KEYS
            + world_records.RECORD_KEYS))
        self.assert_pair(
            'world_records', configure, exclude,
            lambda w: world_records.enabled(w))

    def test_all_record_layers(self):
        def configure(w):
            history_base.configure(w, True)
            econ_records.configure(w, True)
            axiom_records.configure(w, True)
            world_records.configure(w, True)
        exclude = tuple(dict.fromkeys(
            history_base.RECORD_KEYS + econ_records.RECORD_KEYS
            + world_records.RECORD_KEYS + axiom_keys))
        self.assert_pair(
            'all_record_layers', configure, exclude,
            lambda w: bool(w.get('axiom_records', {}).get('choice_pairs'))
            and bool(w.get('econ_exchanges')))

    def test_obs_run_observation_layers_with_stances_media(self):
        # The observation layers of the obs-2026-12-28 bundle
        # (history-records + axiom-records) on top of the same
        # stances+media world, at two seeds.
        def base(w):
            stances.configure(w, True)
            media.configure(w, True)

        def recorded(w):
            base(w)
            history_base.configure(w, True)
            axiom_records.configure(w, True)

        exclude = tuple(dict.fromkeys(
            history_base.RECORD_KEYS + axiom_keys))
        for seed_value in (seed, seed2):
            self.assert_pair(
                f'obs_bundle_history_axiom_seed{seed_value}', recorded, exclude,
                lambda w: 'media_breakdown' in w.get('axiom_records', {}),
                seed=seed_value, configure_a=base)

    def test_observe_count(self):
        # Observation target size only: 0 vs 10 vs 25 members.
        exclude = ('observation', 'tracked')
        worlds = {}
        for count in (0, 10, 25):
            def configure(w, count=count):
                observation.configure(w, count, 'full')
                observation.refresh(w, engine)
            w, traj = run(configure, exclude=exclude)
            worlds[count] = (w, traj)
            self.assertEqual(len(w['observation']['members']),
                             min(count, len(w['actors'])))
        base_w, base_traj = worlds[0]
        for count in (10, 25):
            w, traj = worlds[count]
            rep = report(f'observe_count_0_vs_{count}',
                         base_w, w, exclude, base_traj, traj)
            print('OBS-INDEP ' + json.dumps(rep, ensure_ascii=False))
            self.assertEqual(rep['world_digest_a'],
                             rep['world_digest_b'], rep)
            self.assertEqual(rep['rng_a'], rep['rng_b'], rep)
            self.assertTrue(rep['events_equal'], rep)
            self.assertIsNone(rep['trajectory_first_diff_index'], rep)

    def test_observe_log_granularity(self):
        # Recording granularity only: full vs observed vs summary
        # retention. Retained events must be a subsequence of the
        # full stream; world (events aside), RNG state and the
        # event counters must be identical.
        exclude = ('events',)
        worlds = {}
        for mode in ('full', 'observed', 'summary'):
            def configure(w, mode=mode):
                observation.configure(w, 10, mode)
                observation.refresh(w, engine)
            w, traj = run(configure, log_mode=mode, exclude=exclude)
            # config.log_mode is the setting itself, not world state.
            worlds[mode] = (w, traj)
        full, _full_traj = worlds['full']
        full_ids = [e['id'] for e in full['events']]
        for mode in ('observed', 'summary'):
            w, traj = worlds[mode]
            a = stripped(full, exclude)
            b = stripped(w, exclude)
            a['config'] = dict(a['config'], log_mode=mode)
            rep = {
                'case': f'observe_log_full_vs_{mode}',
                'world_digest_a': run_compare.digest(a),
                'world_digest_b': run_compare.digest(b),
                'world_first_diff': run_compare.first_world_diff(a, b),
                'rng_a': rng_fingerprint(full),
                'rng_b': rng_fingerprint(w),
                'event_counts_equal':
                    full['event_counts'] == w['event_counts'],
                'retained_a': len(full_ids),
                'retained_b': len(w['events']),
                'retained_is_subsequence':
                    [e['id'] for e in w['events']]
                    == [i for i in full_ids
                        if i in {e['id'] for e in w['events']}],
            }
            print('OBS-INDEP ' + json.dumps(rep, ensure_ascii=False))
            self.assertEqual(rep['world_digest_a'],
                             rep['world_digest_b'], rep)
            self.assertEqual(rep['rng_a'], rep['rng_b'], rep)
            self.assertTrue(rep['event_counts_equal'], rep)
            self.assertTrue(rep['retained_is_subsequence'], rep)
            self.assertLess(rep['retained_b'], rep['retained_a'], rep)

    def test_tracked_toggles(self):
        for name in ('affect_snapshots', 'interaction_metrics'):
            rep = tracked_invariance.check_toggle(
                name, seed=seed, periods=periods, actors=actors)
            print('OBS-INDEP ' + json.dumps(
                {'case': name, 'equal': rep['equal'],
                 'engaged': rep['engaged'],
                 'world': rep['world'], 'events': rep['events'],
                 'trajectory': rep['trajectory']}, ensure_ascii=False))
            self.assertTrue(rep['engaged'], rep)
            self.assertTrue(rep['equal'], rep)


if __name__ == '__main__':
    unittest.main()
