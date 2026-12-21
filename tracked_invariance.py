"""Check that observation-only features preserve world state and causal events."""

import argparse
from contextlib import nullcontext
from copy import deepcopy
import json
from unittest.mock import patch

import affect_dynamics
import engine
import life_timeline
import run_compare
import structural_evolution


def baseline_world(seed, actors):
    w = engine.init(seed, actors)
    w.update(social_dynamics_version=1, emotion_version=1,
             affect_dynamics_version=1)
    engine.begin(w)
    return w


def scrub_interactions(w):
    removed = 0
    for entry in w.get('phenomena', {}).get('history', ()):
        if 'interactions' in entry:
            del entry['interactions']
            removed += 1
    return removed


def interaction_output(w):
    """Actual recorded interaction metrics, not the enabling flag."""
    return [entry['interactions'] for entry in w.get('phenomena', {}).get('history', ())
            if entry.get('interactions')]


TOGGLES = {
    'affect_snapshots': dict(
        name='affect_snapshots',
        description='Record affect snapshots during each period.',
        excluded_world_keys=('affect_snapshots',),
        off=lambda w: patch.object(affect_dynamics, 'record_snapshots',
                                   lambda w: None),
        engaged=lambda w: bool(w.get('affect_snapshots')),
    ),
    'interaction_metrics': dict(
        name='interaction_metrics',
        description='Record interaction counts in phenomena history.',
        excluded_world_keys=('interaction_metrics_version',),
        on=structural_evolution.configure_metrics,
        # B2: the version flag alone proves nothing; the toggle counts as
        # engaged only when interaction records were actually produced.
        engaged=lambda w: bool(interaction_output(w)),
        scrub=scrub_interactions,
    ),
}


def advance(w, periods):
    for _ in range(periods):
        engine.step(w)
    return w


def _trajectory(w, periods, exclude=()):
    """Per-period world digests, so mid-run divergence is visible (B3)."""
    digests = []
    for _ in range(periods):
        engine.step(w)
        snapshot = w.copy()
        for key in exclude:
            snapshot.pop(key, None)
        digests.append(run_compare.digest(snapshot))
    return digests


def run_side(seed, periods, actors, toggle_name, side):
    w = baseline_world(seed, actors)
    apply = TOGGLES[toggle_name].get(side)
    context = apply(w) if apply is not None else None
    with context if context is not None else nullcontext():
        return advance(w, periods)


def _run_side_trajectory(seed, periods, actors, toggle_name, side, exclude=()):
    w = baseline_world(seed, actors)
    apply = TOGGLES[toggle_name].get(side)
    context = apply(w) if apply is not None else None
    with context if context is not None else nullcontext():
        digests = _trajectory(w, periods, exclude)
    return w, digests


def _scrubbed_trajectory(seed, periods, actors, toggle_name, side, scrub, exclude=()):
    """Trajectory digests with the toggle's recorded output removed.

    The scrubbed fields are themselves the toggle's output, so a raw
    digest comparison would always differ; compare the worlds with that
    output removed, per period, instead.
    """
    w = baseline_world(seed, actors)
    apply = TOGGLES[toggle_name].get(side)
    context = apply(w) if apply is not None else None
    digests = []
    with context if context is not None else nullcontext():
        for _ in range(periods):
            engine.step(w)
            snapshot = deepcopy(w)
            scrub(snapshot)
            for key in exclude:
                snapshot.pop(key, None)
            digests.append(run_compare.digest(snapshot))
    return digests


def comparison_report(name, off, on, exclude=(), engaged=False, scrub=None,
                      trajectory=None):
    events = run_compare.compare_events(off['events'], on['events'])
    scrubbed_fields = 0
    if scrub is not None:
        off, on = deepcopy(off), deepcopy(on)
        scrubbed_fields = scrub(off) + scrub(on)
    world = run_compare.compare_worlds(off, on, exclude)
    # B1: a check whose subject never actually ran must not pass. The
    # verdict requires engagement as well as equality.
    equal = bool(engaged) and world['equal'] and events['equal']
    if trajectory is not None:
        equal = equal and trajectory['equal']
    return dict(toggle=name, equal=equal, world=world, events=events,
                excluded_world_keys=list(exclude), engaged=engaged,
                scrubbed_fields=scrubbed_fields, trajectory=trajectory)


def check_toggle(toggle_name, seed=1, periods=8, actors=100):
    toggle = TOGGLES[toggle_name]
    exclude = toggle['excluded_world_keys']
    scrub = toggle.get('scrub')
    off, off_digests = _run_side_trajectory(seed, periods, actors, toggle_name,
                                            'off', exclude)
    on, on_digests = _run_side_trajectory(seed, periods, actors, toggle_name,
                                           'on', exclude)
    if scrub is not None:
        off_digests = _scrubbed_trajectory(seed, periods, actors, toggle_name,
                                           'off', scrub, exclude)
        on_digests = _scrubbed_trajectory(seed, periods, actors, toggle_name,
                                          'on', scrub, exclude)
    first_diff = next((i for i, (a, b) in enumerate(zip(off_digests, on_digests))
                       if a != b), None)
    trajectory = dict(equal=first_diff is None and len(off_digests) == len(on_digests),
                      periods=len(off_digests), first_diff_period=first_diff)
    engaged = toggle['engaged']
    return comparison_report(toggle['name'], off, on, exclude,
                             engaged(off) != engaged(on), scrub, trajectory)


def check_custom(setup, seed=1, periods=8, actors=100):
    off = baseline_world(seed, actors)
    setup(off, 'off')
    off_digests = _trajectory(off, periods)
    on = baseline_world(seed, actors)
    setup(on, 'on')
    on_digests = _trajectory(on, periods)
    first_diff = next((i for i, (a, b) in enumerate(zip(off_digests, on_digests))
                       if a != b), None)
    trajectory = dict(equal=first_diff is None and len(off_digests) == len(on_digests),
                      periods=len(off_digests), first_diff_period=first_diff)
    # A custom setup has no toggle whose engagement could be probed; the
    # caller asserts what the setup changed, so treat it as engaged.
    return comparison_report('custom', off, on, engaged=True, trajectory=trajectory)


def check_derivation(seed=1, periods=4, actors=100):
    w = advance(baseline_world(seed, actors), periods)
    k = next(k for k, actor in w['actors'].items()
             if actor['type'] == 'person' and engine.live(actor))
    before = run_compare.digest(w)
    life_timeline.profile(w, k)
    return dict(derivation='life_timeline.profile',
                unchanged=before == run_compare.digest(w), actor=k)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--toggle', choices=(*TOGGLES, 'all'), default='all')
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--periods', type=int, default=8)
    parser.add_argument('--actors', type=int, default=100)
    args = parser.parse_args()
    parameters = dict(seed=args.seed, periods=args.periods, actors=args.actors)
    if args.toggle == 'all':
        reports = [check_toggle(name, **parameters) for name in TOGGLES]
        derivation = check_derivation(**parameters)
        equal = all(report['equal'] for report in reports) and derivation['unchanged']
        result = [*reports, derivation]
    else:
        result = check_toggle(args.toggle, **parameters)
        equal = result['equal']
    print(json.dumps(result, ensure_ascii=False))
    return 0 if equal else 1


if __name__ == '__main__':
    raise SystemExit(main())
