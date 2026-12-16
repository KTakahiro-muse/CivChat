"""Read-only analysis of quasi-parameter changes and institution lifetimes."""

import argparse
import json
from copy import deepcopy
from numbers import Real
from pathlib import Path

import quasi_parameters


def change_points(w):
    points = []
    for entry in quasi_parameters.REGISTRY:
        name = entry['name']
        for period, old, new in quasi_parameters.changes(w, name):
            points.append(dict(period=period, parameter=name, old=old, new=new))
    return sorted(points, key=lambda point: (point['period'], point['parameter']))


def institution_spans(w):
    spans = [
        dict(id=rid, kind=g['kind'], practice=g.get('practice'),
             formed=g['formed'], closed=g.get('closed'),
             status=g.get('status', 'active'), close_reason=g.get('close_reason'))
        for rid, g in w.get('institutions', {}).items()
    ]
    return deepcopy(sorted(spans, key=lambda span: (span['formed'], span['id'])))


def direction_of(old, new, widen_when):
    if widen_when in ('increase', 'decrease'):
        if not all(isinstance(value, Real) and not isinstance(value, bool)
                   for value in (old, new)):
            return None
        if new > old:
            return 'increase'
        if new < old:
            return 'decrease'
    elif widen_when in ('true', 'false'):
        if isinstance(old, bool) and isinstance(new, bool):
            return 'true' if new else 'false'
    return None


def correspondence(w, premises, window=4):
    spans = institution_spans(w)
    rows = []
    for point in change_points(w):
        name = point['parameter']
        if name not in premises:
            continue
        premise = premises[name]
        widen_when = premise['widen_when']
        direction = direction_of(point['old'], point['new'], widen_when)
        effect = None
        if direction is not None:
            effect = 'widened' if direction == widen_when else 'narrowed'

        kinds = premise.get('affects_kinds', ())
        practices = premise.get('affects_practices', ())
        targets = [span for span in spans
                   if span['kind'] in kinds or span['practice'] in practices]
        period = point['period']
        end = period + window
        rows.append(dict(
            point, effect=effect, premise=deepcopy(premise),
            active_at_change=[
                s['id'] for s in targets
                if s['formed'] <= period and (s['closed'] is None or s['closed'] >= period)
            ],
            formed_after=[s['id'] for s in targets if period < s['formed'] <= end],
            closed_after=[
                s['id'] for s in targets if s['closed'] is not None and period < s['closed'] <= end
            ],
        ))
    return rows


def report(w, premises, window=4):
    return dict(change_points=change_points(w),
                correspondence=correspondence(w, premises, window),
                premises=deepcopy(premises), window=window)


def main():
    import play

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_root', type=Path)
    parser.add_argument('premises', type=Path, nargs='?')
    args = parser.parse_args()
    w, _ = play.read(args.run_root)
    if w is None:
        parser.error(f'no checkpoint in {args.run_root}')
    premises = {}
    if args.premises is not None:
        with args.premises.open(encoding='utf-8') as source:
            premises = json.load(source)
    print(json.dumps(report(w, premises), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
