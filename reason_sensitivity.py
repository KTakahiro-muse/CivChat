"""Re-judge saved institution closure evidence under varied parameters.

Dissolution evidence stores at most the last three history entries, so
window variations above three cannot assess longer histories.
"""

import argparse
from copy import deepcopy
import json
from pathlib import Path

import governance
import run


DISSOLUTION_VARIATIONS = [
    {'name': 'threshold_contributors=1', 'overrides': {'threshold_contributors': 1}},
    {'name': 'threshold_contributors=3', 'overrides': {'threshold_contributors': 3}},
    {'name': 'window=2', 'overrides': {'window': 2}},
]
MERGE_VARIATIONS = [
    {'name': 'common_min=1', 'overrides': {'common_min': 1}},
    {'name': 'common_min=3', 'overrides': {'common_min': 3}},
    {'name': 'overlap_threshold=0.5', 'overrides': {'overlap_threshold': 0.5}},
    {'name': 'overlap_threshold=0.7', 'overrides': {'overlap_threshold': 0.7}},
    {'name': 'vote_threshold_scale=0.9', 'overrides': {'vote_threshold_scale': 0.9}},
    {'name': 'vote_threshold_scale=1.1', 'overrides': {'vote_threshold_scale': 1.1}},
]
VARIATIONS = {'inactive_members': DISSOLUTION_VARIATIONS, 'overlap': MERGE_VARIATIONS}


def collect_evidence(world):
    records = []
    for rid, institution in sorted(world.get('institutions', {}).items()):
        if 'close_evidence' in institution:
            evidence = institution['close_evidence']
            records.append(dict(institution=rid, rule=evidence['rule'], evidence=evidence))
    return records


def rejudge(evidence, overrides=None):
    rule = evidence['rule']
    adjusted = deepcopy(evidence)
    adjusted.update(overrides or {})
    if rule == 'inactive_members':
        return governance.judge_dissolution(adjusted)
    if rule == 'overlap':
        if 'vote_threshold_scale' in adjusted:
            scale = adjusted.pop('vote_threshold_scale')
            for vote in adjusted['votes']:
                vote['threshold'] *= scale
        return governance.judge_merge(adjusted)
    raise ValueError(f'Unknown rule: {rule}')


def margin(evidence):
    rule = evidence['rule']
    if rule == 'inactive_members':
        entries = evidence['entries'][-evidence['window']:]
        if not entries:
            return 0.0
        return float(evidence['threshold_contributors'] - 1
                     - max(entry['contributors'] for entry in entries))
    if rule == 'overlap':
        margins = [
            evidence['common'] - evidence['common_min'],
            evidence['overlap_ratio'] - evidence['overlap_threshold'],
        ]
        margins.extend(vote['yes'] - vote['total'] * vote['threshold']
                       for vote in evidence['votes'])
        return float(min(margins))
    raise ValueError(f'Unknown rule: {rule}')


def analyze(records):
    results = []
    aggregate = {
        f"{rule}:{variation['name']}": dict(total=0, flipped=0)
        for rule, variations in VARIATIONS.items()
        for variation in variations
    }
    baseline_mismatches = 0
    for record in records:
        rule = record['rule']
        evidence = record['evidence']
        stored = evidence['decision']
        baseline = rejudge(evidence)
        baseline_match = baseline == stored
        baseline_mismatches += not baseline_match
        outcomes = []
        for variation in VARIATIONS[rule]:
            name = variation['name']
            decision = rejudge(evidence, variation['overrides'])
            flipped = decision != baseline
            outcomes.append(dict(name=name, decision=decision, flipped=flipped))
            counts = aggregate[f'{rule}:{name}']
            counts['total'] += 1
            counts['flipped'] += flipped
        results.append(dict(institution=record['institution'], rule=rule,
                            stored_decision=stored, baseline_decision=baseline,
                            baseline_match=baseline_match, margin=margin(evidence),
                            variations=outcomes))
    return dict(records=results, aggregate=aggregate, baseline_mismatches=baseline_mismatches)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    world, _ = run.load(args.root)
    report = analyze(collect_evidence(world))
    print(json.dumps(report, ensure_ascii=False))
    return 1 if report['baseline_mismatches'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
