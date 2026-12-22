"""Read-only comparison of two CivChat runs.

What ``equal`` means (review包1 #26, #27 -- the scope is part of the
result, not an assumption):

- world: the loaded world states are identical (minus excluded keys).
- events: the event streams are identical AND both sides were actually
  observable. A side whose event journal is missing reports coverage
  None; two unobservable streams are *not* equal -- "no events seen"
  and "events not observable" are different findings, and treating
  missing data on both sides as a match would certify nothing.
- physics: the checkpoint physics directories (the durable physics
  engine state, including its RNG state) are byte-identical. One side
  having physics state and the other not is a difference; neither side
  having any is not. Roots that are not run directories at all (the
  injected-loader path used by unit tests) report 'not_checked' and do
  not block equality.
"""

import argparse
import hashlib
import json
from itertools import zip_longest
from pathlib import Path

import event_journal
import run


def _jsonable(obj):
    # Loaded worlds can carry lazy Mapping proxies (EmotionStore for
    # emotion_records, E-23): json.dumps cannot serialize them and
    # the comparison used to die with TypeError on default settings.
    # Materialize mappings as plain dicts (sorted by the dumps call
    # below) and sets as sorted lists, recursively.
    from collections.abc import Mapping
    if isinstance(obj, Mapping):
        return {str(key): _jsonable(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(value) for value in obj]
    return obj


def canonical(obj):
    return json.dumps(_jsonable(obj), sort_keys=True,
                      separators=(',', ':'),
                      ensure_ascii=False).encode('utf-8')


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def first_world_diff(a, b, path=''):
    from collections.abc import Mapping
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        a, b = dict(a), dict(b)
    if type(a) is not type(b):
        return path
    if isinstance(a, dict):
        for key in sorted(a.keys() | b.keys()):
            child = f'{path}.{key}' if path else str(key)
            if key not in a or key not in b:
                return child
            diff = first_world_diff(a[key], b[key], child)
            if diff is not None:
                return diff
    elif isinstance(a, list):
        for i, (left, right) in enumerate(zip(a, b)):
            diff = first_world_diff(left, right, f'{path}[{i}]')
            if diff is not None:
                return diff
        if len(a) != len(b):
            return f'{path}[{min(len(a), len(b))}]'
    elif a != b or (isinstance(a, float) and canonical(a) != canonical(b)):
        return path
    return None


def compare_worlds(a, b, exclude=()):
    left, right = a.copy(), b.copy()
    for key in exclude:
        left.pop(key, None)
        right.pop(key, None)
    diff = first_world_diff(left, right)
    return dict(equal=diff is None, digest_a=digest(left), digest_b=digest(right),
                first_diff=diff)


def event_stream(root):
    events = event_journal.query(root, limit=10**9)['events']
    return sorted(events, key=lambda event: event['id'])


def event_stream_with_coverage(root):
    """(events, coverage); coverage is None when there is no journal."""
    result = event_journal.query(root, limit=10**9)
    return (sorted(result['events'], key=lambda event: event['id']),
            result['coverage'])


def _physics_state(root):
    """('present', digest) | ('absent', None) | ('not_checked', None)."""
    root = Path(root)
    marker_file = root / 'LATEST'
    if not marker_file.is_file():
        return 'not_checked', None
    name = marker_file.read_text().strip()
    physics = root / name / 'physics'
    if not physics.is_dir():
        return 'absent', None
    rows = {}
    for f in sorted(physics.rglob('*')):
        if f.is_file():
            rows[f.relative_to(physics).as_posix()] = hashlib.sha256(
                f.read_bytes()).hexdigest()
    return 'present', digest(rows)


def compare_physics(root_a, root_b):
    state_a, digest_a = _physics_state(root_a)
    state_b, digest_b = _physics_state(root_b)
    if 'not_checked' in (state_a, state_b):
        return dict(equal=True, status='not_checked',
                    digest_a=digest_a, digest_b=digest_b)
    if state_a != state_b:
        return dict(equal=False, status='present_one_side',
                    digest_a=digest_a, digest_b=digest_b)
    if state_a == 'absent':
        return dict(equal=True, status='absent_both',
                    digest_a=None, digest_b=None)
    return dict(equal=digest_a == digest_b, status='compared',
                digest_a=digest_a, digest_b=digest_b)


def first_event_diff(ea, eb):
    for i, (a, b) in enumerate(zip_longest(ea, eb)):
        if a is None or b is None or canonical(a) != canonical(b):
            return dict(index=i, id_a=None if a is None else a['id'],
                        id_b=None if b is None else b['id'])
    return None


def compare_events(ea, eb):
    diff = first_event_diff(ea, eb)
    return dict(equal=diff is None, count_a=len(ea), count_b=len(eb), first_diff=diff)


_MISSING = object()


def compare_event_iters(ea, eb, count_a=None, count_b=None):
    """Streaming comparison of two event iterators, in iteration order.

    Both sides are advanced together and reading stops at the first
    difference, so neither side is ever materialized as a list.
    count_a / count_b are the total event counts, when the caller can
    supply them without reading every event (None means not obtained);
    consumed_a / consumed_b are how many events were actually read from
    each side, which is smaller than the total when the comparison
    stopped early.
    """
    consumed_a = consumed_b = 0
    diff = None
    for i, (a, b) in enumerate(zip_longest(ea, eb, fillvalue=_MISSING)):
        if a is not _MISSING:
            consumed_a += 1
        if b is not _MISSING:
            consumed_b += 1
        if a is _MISSING or b is _MISSING or canonical(a) != canonical(b):
            diff = dict(index=i,
                        id_a=None if a is _MISSING else a['id'],
                        id_b=None if b is _MISSING else b['id'])
            break
    return dict(equal=diff is None, count_a=count_a, count_b=count_b,
                consumed_a=consumed_a, consumed_b=consumed_b, first_diff=diff)


def event_iter(root):
    """Compare-only streaming path: events in ascending id order, one by one."""
    return event_journal.iter_events(root)


def event_total(root):
    """Total event count from journal metadata, without reading events."""
    return event_journal.event_count(root)


def compare_events_streaming(root_a, root_b):
    return compare_event_iters(event_iter(root_a), event_iter(root_b),
                               count_a=event_total(root_a),
                               count_b=event_total(root_b))


def compare(root_a, root_b, exclude_world_keys=(), load_world=None, load_events=None):
    if load_world is None:
        load_world = lambda root: run.load(Path(root))
    world = compare_worlds(load_world(root_a)[0], load_world(root_b)[0], exclude_world_keys)
    if load_events is None:
        # Default path: streaming comparison, so long runs are compared
        # without materializing either event list. Coverage comes from
        # journal metadata: a side with no journal is unobservable, so
        # its (empty) stream certifies nothing (#27).
        events = compare_events_streaming(root_a, root_b)
        coverage_a = event_journal.coverage(root_a)
        coverage_b = event_journal.coverage(root_b)
    else:
        loaded_a, loaded_b = load_events(root_a), load_events(root_b)
        # An injected loader may return a bare event list; that legacy path
        # carries no coverage information and keeps the old semantics.
        events_a, coverage_a = loaded_a if isinstance(loaded_a, tuple) else (loaded_a, 'not_checked')
        events_b, coverage_b = loaded_b if isinstance(loaded_b, tuple) else (loaded_b, 'not_checked')
        events = compare_events(events_a, events_b)
    events['coverage_a'] = coverage_a
    events['coverage_b'] = coverage_b
    if coverage_a is None or coverage_b is None:
        # At least one side's events are unobservable, so a match of
        # the (possibly empty) streams certifies nothing (#27).
        events['equal'] = False
        events['unverifiable'] = True
    physics = compare_physics(root_a, root_b)
    return dict(world=world, events=events, physics=physics,
                equal=world['equal'] and events['equal'] and physics['equal'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root_a')
    parser.add_argument('root_b')
    parser.add_argument('--exclude', nargs='+', default=())
    args = parser.parse_args()
    result = compare(args.root_a, args.root_b, args.exclude)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['equal'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
