"""Read-only drift / conversion candidate analysis.

This module sits on top of the quasi-parameter history (U15-a), the
correspondence analysis (U15-b), institution histories and governance
motions. It reports *candidates only*: the world's records do not contain
an institution's purpose, so a conversion in the strong sense cannot be
determined from them. All judgement rules (which parameters count as the
environment of which institutions, which metric shifts matter, which
use-profile indicators to watch) are caller-supplied premises, echoed in
the report and never written back into the world.
"""

import argparse
import json
from copy import deepcopy
from pathlib import Path

import quasi_parameter_analysis as base


def _window_stats(rows):
    n = len(rows)
    if not n:
        return None
    contribution = sum(
        (row.get('contributors', 0) / row['members']) if row.get('members') else 0.0
        for row in rows) / n
    transfers = sum(row.get('transfers', 0) for row in rows) / n
    distribution_rate = sum(1 for row in rows if row.get('distributed', 0) > 0) / n
    balance_change = rows[-1].get('balance', 0) - rows[0].get('balance', 0)
    if distribution_rate >= 0.5:
        activity_mode = 'distributing'
    elif balance_change > 0:
        activity_mode = 'accumulating'
    elif transfers == 0 and not any(row.get('distributed', 0) > 0 for row in rows):
        activity_mode = 'inactive'
    else:
        activity_mode = 'transferring'
    return dict(
        periods=[rows[0]['period'], rows[-1]['period']], n=n,
        contribution_rate=round(contribution, 6),
        transfers_per_period=round(transfers, 6),
        distribution_rate=round(distribution_rate, 6),
        distributed_total=sum(row.get('distributed', 0) for row in rows),
        balance_change=balance_change,
        activity_mode=activity_mode,
        knowledge_mode=any('knowledge_session' in row for row in rows),
        blocked_mode=any(row.get('blocked_trust', 0) for row in rows),
    )


def _passed_motion_periods(g):
    periods = []
    for motion in g.get('motions', []):
        if motion.get('status') == 'passed':
            periods.append(motion.get('resolved', motion.get('period')))
    return [p for p in periods if isinstance(p, int)]


def _related_points(points, premises, span):
    environment = premises.get('environment', {})
    related = []
    for point in points:
        premise = environment.get(point['parameter'])
        if not premise:
            continue
        if (span['kind'] in premise.get('affects_kinds', ())
                or span['practice'] in premise.get('affects_practices', ())):
            related.append(point)
    return related


def _shifted_metrics(before, after, thresholds):
    shifted = {}
    for name, threshold in thresholds.items():
        if name in before and name in after:
            delta = round(abs(after[name] - before[name]), 6)
            if delta >= threshold:
                shifted[name] = dict(before=before[name], after=after[name],
                                     delta=delta, threshold=threshold)
    return shifted


def report(w, premises, window=4):
    premises = deepcopy(premises)
    thresholds = premises.get('thresholds', {})
    indicators = premises.get('conversion_indicators', [])
    points = base.change_points(w)
    spans = {span['id']: span for span in base.institution_spans(w)}
    groups = {rid: g for rid, g in w.get('institutions', {}).items()}
    found = {name: [] for name in
             ('drift_candidates', 'conversion_candidates', 'ambiguous',
              'unexplained_shift')}
    seen = set()

    for rid in sorted(spans):
        span = spans[rid]
        g = groups.get(rid, {})
        history = sorted(g.get('history', []), key=lambda row: row['period'])
        if len(history) < 2 * window:
            continue
        by_period = {row['period']: row for row in history}
        related = _related_points(points, premises, span)
        related_periods = {point['period'] for point in related}
        motion_periods = _passed_motion_periods(g)
        first = history[0]['period'] + window
        last = history[-1]['period'] - window + 1
        for anchor in range(first, last + 1):
            pre_rows = [by_period.get(p) for p in range(anchor - window, anchor)]
            post_rows = [by_period.get(p) for p in range(anchor, anchor + window)]
            if any(row is None for row in pre_rows + post_rows):
                continue
            if span['closed'] is not None and span['closed'] <= anchor + window - 1 \
                    and span['closed'] > anchor:
                continue  # series truncated by closure inside the post window
            start, end = anchor - window, anchor + window - 1
            formal = [p for p in motion_periods if start <= p <= end]
            if formal:
                continue
            before = _window_stats(pre_rows)
            after = _window_stats(post_rows)
            shifted = _shifted_metrics(before, after, thresholds)
            changed_indicators = [name for name in indicators
                                  if before.get(name) != after.get(name)]
            env_points = [point for point in related if point['period'] == anchor]
            if env_points and shifted and changed_indicators:
                label = 'ambiguous'
            elif env_points and shifted:
                label = 'drift_candidates'
            elif env_points and changed_indicators:
                label = 'ambiguous'
            elif not env_points and changed_indicators:
                label = 'conversion_candidates'
            elif not env_points and shifted:
                label = 'unexplained_shift'
            else:
                continue
            key = (rid, label)
            if key in seen:
                continue
            seen.add(key)
            found[label].append(dict(
                institution=rid, kind=span['kind'], practice=span['practice'],
                anchor=anchor, window=window,
                passed_motions_in_window=formal,
                environment_changes=deepcopy(env_points),
                shifted_metrics=shifted,
                changed_indicators=changed_indicators,
                before=before, after=after,
            ))

    return dict(
        status='candidates_only',
        note=('Candidates are premises-relative readings of recorded '
              'execution statistics. Conversion in particular is reported '
              'only through caller-selected use-profile proxy indicators; '
              'institutional purposes are not recorded in the world.'),
        premises=premises, window=window,
        environment_scope=sorted(premises.get('environment', {})),
        **found,
    )


def main():
    import play

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_root', type=Path)
    parser.add_argument('premises', type=Path)
    parser.add_argument('--window', type=int, default=4)
    args = parser.parse_args()
    w, _ = play.read(args.run_root)
    if w is None:
        parser.error(f'no checkpoint in {args.run_root}')
    with args.premises.open(encoding='utf-8') as source:
        premises = json.load(source)
    print(json.dumps(report(w, premises, window=args.window),
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
