"""Read-only comparison of two CivChat runs."""

import argparse
import hashlib
import json
from itertools import zip_longest
from pathlib import Path

import event_journal
import run


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False).encode('utf-8')


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def first_world_diff(a, b, path=''):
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
        # without materializing either event list.
        events = compare_events_streaming(root_a, root_b)
    else:
        events = compare_events(load_events(root_a), load_events(root_b))
    return dict(world=world, events=events, equal=world['equal'] and events['equal'])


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
