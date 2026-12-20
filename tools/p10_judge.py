"""P10 preregistered judgment (prepared ahead, plan proposal F).

The indicator definitions, thresholds and run shape are fixed by the
preregistration document (~/workspace/civchat/CivChat_P10事前登録
_2026-12-19.md) *before* the P10 long run exists, so that when the
run completes the judgment runs mechanically:

    python tools/p10_judge.py --run <treatment run dir> \
        --baseline-run <shuffle-control run dir>

Indicators (preregistered):
  I1 trait divergence vs drift baseline. The treatment run's final
     divergence (emotion_evolution stats) against the shuffle
     control's. Verdict 'exceeds_baseline' when the treatment value
     is strictly greater; this is the only verdict with a gate-like
     reading, and even here the plan's rule applies: indicators and
     baselines only, no narrative selection.
  I2 trait frequency x population dynamics correlation. Pearson r
     between the per-period divergence series and the population
     series; |r| >= 0.3 is flagged 'associated' (observation
     threshold, not a gate).
  I3 dissonance resolution paths (P6c output, included by the
     2026-12-19 dependency judgment): the resolution breakdown
     proportions and the half-life. Observation only.
  I4 constraint adoption (P7 output, same judgment): whether any
     tool stance was adopted, and how many enforcement records the
     run produced. Observation only.
  Premise counts (stance-proposals unit, J6): I3 and I4 also carry
     the number of stance motions proposed and the number of
     institutions holding a current stance, so a zero caused by a
     missing front end is distinguishable from a zero at the later
     gates in the judgment JSON alone.

Worlds that lack a layer report None for its indicators instead of
failing: a run without the layer is itself a recorded condition.
"""

import argparse
import json
import math
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

ASSOCIATION_THRESHOLD = 0.3


def _pearson(xs, ys):
    n = min(len(xs), len(ys))
    if n < 3:
        return None
    xs, ys = xs[:n], ys[:n]
    mx = sum(xs) / n
    my = sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 0 or syy <= 0:
        return None
    return round(sxy / math.sqrt(sxx * syy), 6)


def _divergence_series(w):
    state = w.get('emotion_evolution')
    if not state:
        return None
    return state.get('stats', {}).get('divergence', [])


def _stance_premise(w):
    """Premise counts for I3/I4 (stance-proposals unit, J6): how many
    stance motions were proposed at all, and how many institutions
    hold a current stance of any type. A zero I3/I4 with zero premise
    counts means the front end never fired; a zero with nonzero
    counts means the later gates did not engage -- the two zeros
    read differently, so the counts ride along in the judgment."""
    motions = 0
    with_current = 0
    for g in w.get('institutions', {}).values():
        motions += sum(1 for m in g.get('motions', [])
                       if m.get('field') == 'stance')
        chains = g.get('stances') or {}
        current = False
        for chain in chains.values():
            for record in chain['versions']:
                if record['action'] == 'adopt':
                    current = True
                elif record['action'] == 'repeal':
                    current = False
        if current:
            with_current += 1
    return {'stance_motions': motions,
            'institutions_with_current_stance': with_current}


def compute_indicators(w, baseline=None):
    out = {'I1': None, 'I2': None, 'I3': None, 'I4': None}
    premise = _stance_premise(w)
    series = _divergence_series(w)
    if series:
        final = series[-1]['value']
        base_series = _divergence_series(baseline) if baseline else None
        base_final = base_series[-1]['value'] if base_series else None
        out['I1'] = {
            'treatment_final_divergence': final,
            'baseline_final_divergence': base_final,
            'verdict': ('exceeds_baseline'
                        if base_final is not None and final > base_final
                        else 'not_above_baseline'
                        if base_final is not None else 'no_baseline'),
        }
        population = w.get('population_history', [])
        values = [row['value'] for row in series]
        # Align by period: population_history is per period from 0;
        # the divergence series starts at its first recorded period.
        offset = series[0]['period'] - 1
        aligned = population[offset:offset + len(values)]
        r = _pearson(values, [float(x) for x in aligned])
        out['I2'] = {'pearson_r': r,
                     'flag': ('associated'
                              if r is not None
                              and abs(r) >= ASSOCIATION_THRESHOLD
                              else 'not_flagged')}
    state = w.get('dissonance')
    if state is not None:
        import dissonance
        breakdown = dissonance.resolution_breakdown(w)
        total = sum(breakdown.values())
        proportions = {k: (round(v / total, 6) if total else 0.0)
                       for k, v in breakdown.items()}
        out['I3'] = {'breakdown': breakdown, 'proportions': proportions,
                     'half_life': dissonance.half_life(w),
                     'premise': premise}
    tools = w.get('constraint_tools')
    adopted = 0
    for g in w.get('institutions', {}).values():
        chain = (g.get('stances') or {}).get('tool')
        if chain:
            adopted += sum(1 for v in chain['versions']
                           if v['action'] == 'adopt')
    out['I4'] = {'tool_adoptions': adopted,
                 'enforcements': (len(tools['enforcements'])
                                  if tools else 0),
                 'cases': (len(tools['cases']) if tools else 0),
                 'premise': premise}
    return out


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    parser.add_argument('--baseline-run')
    args = parser.parse_args(argv)
    import run as run_module
    w, _plan = run_module.load(Path(args.run))
    baseline = None
    if args.baseline_run:
        baseline, _ = run_module.load(Path(args.baseline_run))
    print(json.dumps(compute_indicators(w, baseline),
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
