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
     baselines only, no narrative selection. The comparison is
     only pronounced on an eligible baseline: same seed, same
     parameters, the shuffle switch on the baseline and off the
     treatment, and a divergence series covering the same periods
     (a baseline that stopped early, ran unshuffled, or used
     different parameters is reported 'ineligible_baseline' with
     the reasons, and a final divergence that could not be
     computed is 'not_computable').
  I2 trait frequency x population dynamics correlation. Pearson r
     between the per-period divergence series and the population
     series, paired by period; |r| >= 0.3 is flagged 'associated'
     (observation threshold, not a gate). When r cannot be
     computed the flag is 'not_computable', so an unmeasurable
     correlation is never recorded as no association. Read the
     flag as what it measures: an association between the
     divergence index and the population level. It does not
     directly measure trait frequencies against population
     dynamics, and a shared trend can produce it.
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


def _baseline_eligibility(w, baseline):
    """Why the baseline run cannot carry the I1 comparison, as a
    list of problems (empty when it can). The preregistration
    fixes the baseline as the same world and the same rates with
    only the transmission shuffled, both runs complete over the
    same periods: pronouncing 'exceeds_baseline' against a
    baseline that stopped early, ran unshuffled, or used
    different parameters would judge a comparison that was never
    the registered one."""
    problems = []
    series = _divergence_series(w)
    base_series = _divergence_series(baseline)
    if not base_series:
        problems.append('baseline run has no divergence series')
    elif not series or [row['period'] for row in base_series] \
            != [row['period'] for row in series]:
        problems.append('baseline divergence series does not cover '
                        'the treatment periods')
    if baseline.get('seed') != w.get('seed'):
        problems.append('baseline seed differs from the treatment seed')
    if (baseline.get('emotion_evolution') or {}).get('params') \
            != (w.get('emotion_evolution') or {}).get('params'):
        problems.append('baseline emotion-evolution parameters '
                        'differ from the treatment parameters')
    if w.get('emotion_transmission_shuffle'):
        problems.append('treatment run itself carries the shuffle switch')
    if not baseline.get('emotion_transmission_shuffle'):
        problems.append('baseline run does not carry the shuffle switch')
    return problems


def compute_indicators(w, baseline=None):
    out = {'I1': None, 'I2': None, 'I3': None, 'I4': None}
    premise = _stance_premise(w)
    series = _divergence_series(w)
    if series:
        final = series[-1]['value']
        base_series = _divergence_series(baseline) if baseline else None
        base_final = base_series[-1]['value'] if base_series else None
        eligibility = (_baseline_eligibility(w, baseline)
                       if baseline is not None else [])
        if baseline is None:
            verdict = 'no_baseline'
        elif eligibility:
            verdict = 'ineligible_baseline'
        elif final is None or base_final is None:
            verdict = 'not_computable'
        elif final > base_final:
            verdict = 'exceeds_baseline'
        else:
            verdict = 'not_above_baseline'
        out['I1'] = {
            'treatment_final_divergence': final,
            'baseline_final_divergence': base_final,
            'verdict': verdict,
            'eligibility': eligibility,
        }
        # Pair by period, not by position: population_history[i]
        # is the population at the end of period i+1, and each
        # divergence entry names its own period. A period whose
        # divergence could not be computed (value None) or that
        # has no population entry is left out of the pairing
        # instead of shifting every later pair out of alignment.
        population = w.get('population_history', [])
        pairs = [(row['value'], float(population[row['period'] - 1]))
                 for row in series
                 if row['value'] is not None
                 and 0 < row['period'] <= len(population)]
        r = _pearson([value for value, _ in pairs],
                     [pop for _, pop in pairs])
        out['I2'] = {'pearson_r': r,
                     'flag': ('not_computable' if r is None else
                              'associated'
                              if abs(r) >= ASSOCIATION_THRESHOLD
                              else 'not_flagged'),
                     'paired_periods': len(pairs)}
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
    if tools is not None:
        adopted = 0
        for g in w.get('institutions', {}).values():
            chain = (g.get('stances') or {}).get('tool')
            if chain:
                adopted += sum(1 for v in chain['versions']
                               if v['action'] == 'adopt')
        out['I4'] = {'tool_adoptions': adopted,
                     'enforcements': len(tools['enforcements']),
                     'cases': len(tools['cases']),
                     'premise': premise}
    # A world without the constraint-tools layer leaves I4 as
    # None, as the preregistration prescribes for a missing layer:
    # reporting adoptions/enforcements of 0 there would read as a
    # layer that ran and produced nothing, which is a different
    # (and stronger) statement than the layer being absent.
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
