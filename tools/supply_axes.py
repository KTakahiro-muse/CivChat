"""Supply-principle experiment (Q7) observation axes S1-S5.

Definitions are fixed by the preregistration document
(~/workspace/civchat/CivChat_供給原理実験_事前登録_2026-12-20.md
section 5.2) before the runs exist:

Naming note (fixed 2026-12-20, large-review package 3 #22): the
condition name 'unconditional' (無条件で) means only that the seasonal
envelope's per-person allocation weights are uniform (weight 1 for
everyone). It is NOT an unconditional benefit: payment still goes
through the common purchase skeleton and is capped by each person's
quoted labour output, so a person with zero labour output receives
zero. The name is kept unchanged because it is a stored world value
('supply_principle') and a CLI flag value: renaming it would break
saved worlds and recorded runs. Read and report results as
"equal weighting of the purchase envelope", never as
"unconditional grants".

    python tools/supply_axes.py --run <run dir> [--label B]

Observation-side only: reads the event journal and the final world,
consumes no RNG and changes nothing. Data sources are limited to
those common to all conditions (payment / activity /
regional_real_economy events, the final world, and the engine's
background_flows ledger). An axis whose data source does not exist
reports None ('not_computable') instead of substituting another
source (preregistration section 5). The eight main axes of the N9a
preregistration are computed by tools/n9a_axes.py unchanged and are
not duplicated here.

Axes:
  S1 supply_distribution
      Per recipient actor, the total background-purchase receipts
      (payment events whose reason is one of SUPPLY_REASONS and
      whose recipient is the actor), over the whole run and per
      100-period block: Gini coefficient over the recipient
      universe, the share of the top 10% of recipients, and the
      share of the universe that received zero. The recipient
      universe is the final world's actor ids minus the background
      sector id 'BACKGROUND'. A cross-check total from
      background_flows (by_reason outflows for the same reasons) is
      annexed when the ledger exists.
  S2 principle_correlation (manipulation check)
      Per actor, total receipts (as in S1) against each principle
      variable's per-actor total, as Spearman rank correlations
      over actors present in both series:
        activity   activity events with activity in
                   (work, production): hours + successes summed.
        need       per-actor totals from w['supply_need_total'],
                   recorded by engine.begin in configured worlds.
                   Absent key -> this variable is not computable
                   (no substitute source, preregistration 5.2).
        relational neighbour degree in the final world
                   (len of w['neighbors'][actor]); period-resolved
                   relation amounts are not available and that is
                   stated in the output note.
        creative   w['supply_creative_total'] (configured worlds),
                   cross-checked against activity events for
                   create / publication successes; the event-based
                   series is used when the world key is absent.
      Whether the own-principle variable has the highest
      correlation is a manipulation check only, recorded separately
      from the descriptive results.
  S3 turnover
      Per 100-period block: recipient set, its Jaccard overlap with
      the previous block, total receipts and recipient count.
  S4 non_fiscal_subtotal
      Total payment flow minus the fiscal circulation: payments
      with reason '集約部門からの公収入' (public revenue, law 8)
      and '通常生活・組織運営費' (living / operating costs,
      law 12) are excluded; the excluded amounts are annexed.
  S5 real_economy_fulfilment
      From regional_real_economy events: per 100-period block, the
      summed unmet and consumed amounts and the unmet ratio
      unmet / (unmet + consumed). No such events -> not computable.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / 'tools'))

import n9a_axes  # noqa: E402  (reuses the journal reader)

SUPPLY_REASONS = ('労働・標準事業の成果購入', '背景読者の購入',
                  '季末未使用需要の精算')
FISCAL_REASONS = ('集約部門からの公収入', '通常生活・組織運営費')
BG = 'BACKGROUND'
BLOCK = 100


def _gini(values):
    values = sorted(values)
    n = len(values)
    total = sum(values)
    if not n or total <= 0:
        return None
    cum = sum((i + 1) * v for i, v in enumerate(values))
    return round((2 * cum) / (n * total) - (n + 1) / n, 6)


def _distribution_row(totals, universe):
    vals = [totals.get(k, 0) for k in universe]
    total = sum(vals)
    if not universe:
        return None
    ordered = sorted(vals, reverse=True)
    top_n = max(1, -(-len(ordered) // 10))
    return {
        'recipients': sum(1 for v in vals if v > 0),
        'universe': len(universe),
        'total_cents': total,
        'gini': _gini(vals),
        'top_decile_share': (round(sum(ordered[:top_n]) / total, 6)
                             if total else None),
        'zero_share': round(sum(1 for v in vals if v == 0)
                            / len(vals), 6),
    }


def _ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for t in range(i, j + 1):
            ranks[order[t]] = avg
        i = j + 1
    return ranks


def _spearman(xs, ys):
    if len(xs) < 3:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    n = len(xs)
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx)
           * sum((b - my) ** 2 for b in ry)) ** 0.5
    if not den:
        return None
    return round(num / den, 6)


def compute_axes(root):
    root = Path(root)
    import run as run_module
    w, _plan = run_module.load(root)
    universe = [k for k in w.get('actors', {}) if k != BG]

    receipts = Counter()
    receipts_block = defaultdict(Counter)
    activity_totals = Counter()
    creative_events = Counter()
    fiscal = Counter()
    total_payment = 0
    unmet_block = Counter()
    consumed_block = Counter()
    saw_real = False

    kinds = ('payment', 'activity', 'regional_real_economy')
    for event in n9a_axes._iter_events(root, kinds):
        kind = event.get('kind')
        period = event.get('period', 0)
        block = period // BLOCK
        if kind == 'payment':
            cents = event.get('cents', 0)
            total_payment += cents
            reason = event.get('reason')
            if reason in FISCAL_REASONS:
                fiscal[reason] += cents
            if reason in SUPPLY_REASONS and event.get('payee') not in (None, BG):
                receipts[event['payee']] += cents
                receipts_block[block][event['payee']] += cents
        elif kind == 'activity':
            name = event.get('activity')
            actor = event.get('actor')
            if name in ('work', 'production'):
                activity_totals[actor] += (event.get('hours', 0)
                                           + event.get('successes', 0))
            if name in ('create', 'publication'):
                creative_events[actor] += event.get('successes', 0)
        elif kind == 'regional_real_economy':
            saw_real = True
            unmet_block[block] += event.get('unmet', 0)
            consumed_block[block] += event.get('consumed', 0)

    axes = {}

    # S1
    blocks = {}
    for block in sorted(receipts_block):
        row = _distribution_row(receipts_block[block], universe)
        if row:
            blocks[str(block)] = row
    s1 = _distribution_row(receipts, universe)
    if s1 is not None:
        s1['blocks'] = blocks
        ledger = w.get('background_flows')
        if ledger:
            cross = 0
            for row in ledger.values():
                for reason in SUPPLY_REASONS:
                    cell = row.get('by_reason', {}).get(reason, {})
                    cross += cell.get('out', 0) - cell.get('in', 0)
            s1['background_flows_crosscheck_cents'] = cross
    axes['S1_supply_distribution'] = s1

    # S2
    variables = {}
    variables['activity'] = dict(activity_totals)
    if 'supply_need_total' in w:
        variables['need'] = dict(w['supply_need_total'])
    else:
        variables['need'] = None
    neighbors = w.get('neighbors', {})
    variables['relational'] = {k: len(neighbors.get(k, []))
                               for k in universe}
    if 'supply_creative_total' in w:
        variables['creative'] = dict(w['supply_creative_total'])
    elif creative_events:
        variables['creative'] = dict(creative_events)
    else:
        variables['creative'] = None
    correlations = {}
    for name, series in variables.items():
        if series is None:
            correlations[name] = None
            continue
        common = [k for k in universe
                  if k in series or k in receipts]
        xs = [receipts.get(k, 0) for k in common]
        ys = [series.get(k, 0) for k in common]
        correlations[name] = _spearman(xs, ys)
    own = {'activity': 'activity', 'need': 'need',
           'unconditional': None, 'random': None,
           'relational': 'relational', 'creative': 'creative',
           'none': None}.get(w.get('supply_principle'))
    check = None
    if own and correlations.get(own) is not None:
        others = [v for k2, v in correlations.items()
                  if k2 != own and v is not None]
        check = {'own_variable': own,
                 'own_correlation': correlations[own],
                 'own_is_highest': (all(correlations[own] >= v
                                        for v in others)
                                    if others else None)}
    axes['S2_principle_correlation'] = {
        'correlations': correlations,
        'manipulation_check': check,
        'note': ('relational uses the final-world degree only; '
                 'period-resolved relation amounts are not '
                 'available in the journal'),
    }

    # S3
    s3 = {}
    prev_set = None
    for block in sorted(receipts_block):
        current = {k for k, v in receipts_block[block].items() if v > 0}
        s3[str(block)] = {
            'recipients': len(current),
            'total_cents': sum(receipts_block[block].values()),
            'jaccard_with_previous': (
                round(len(current & prev_set)
                      / len(current | prev_set), 6)
                if prev_set is not None and (current | prev_set)
                else None),
        }
        prev_set = current
    axes['S3_turnover'] = s3 or None

    # S4
    axes['S4_non_fiscal_subtotal'] = {
        'total_payment_cents': total_payment,
        'excluded_fiscal_cents': dict(fiscal),
        'non_fiscal_cents': total_payment - sum(fiscal.values()),
    }

    # S5
    if saw_real:
        s5 = {}
        for block in sorted(set(unmet_block) | set(consumed_block)):
            unmet = unmet_block.get(block, 0)
            consumed = consumed_block.get(block, 0)
            s5[str(block)] = {
                'unmet': unmet,
                'consumed': consumed,
                'unmet_ratio': (round(unmet / (unmet + consumed), 6)
                                if unmet + consumed else None),
            }
        axes['S5_real_economy_fulfilment'] = s5
    else:
        axes['S5_real_economy_fulfilment'] = None

    return axes


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    parser.add_argument('--label')
    args = parser.parse_args(argv)
    axes = compute_axes(args.run)
    out = {'run': str(args.run), 'label': args.label, 'axes': axes}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
