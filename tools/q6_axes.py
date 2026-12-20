"""Q6 law-identification observation axes.

Companion to tools/n9a_axes.py (preregistration J10): the eight N9a
axes are computed by importing that module read-only, and this script
adds the Q6-specific readings fixed by the Q6 preregistration
(2026-12-20, section 5):

  operation_check   per-condition manipulation checks (section 5.3):
                    the payment reasons / recipients / actor counts
                    that must show the condition actually took
                    effect. A condition whose check fails is not
                    described further (preregistration section 5.3).
  measure_split     the three-way measure (need / affordable /
                    consumed) aggregated from the
                    regional_real_economy events, with the gaps
                    purchasing-power shortfall (N-D), supply
                    shortfall (D-C) and total unmet (N-C).
  trade_split       regional trade volume vs realized, aggregated
                    from the same events.
  accounting        background-sector flows from the final world's
                    background_flows ledger (direction and reason
                    breakdown, net inflow), final money stocks and
                    concentration, and the identity check
                    BG balance == -net inflow.
  industries        final market_history snapshot: per-region,
                    per-industry output / planned / price / supply.
  internal_recipients
                    condition (b) only: the distribution of
                    living-cost payments whose payee is not the
                    background sector (recipients, their industries,
                    concentration of received amounts).

The script is observation-side only: it reads the final world and
the event journal of a finished run, consumes no RNG and changes
nothing. A reading whose data source does not exist in the run is
reported as None ('not_computable') instead of being substituted
(preregistration section 5).

    python tools/q6_axes.py --run <run dir> [--label (a)]
"""

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / 'tools'))

import n9a_axes  # noqa: E402

BG = 'BACKGROUND'
LIVING_COST_REASON = '通常生活・組織運営費'
SALE_REASON = '物品・利用権の購入'
BG_PURCHASE_REASONS = ('労働・標準事業の成果購入', '背景読者の購入',
                       '季末未使用需要の精算')
EVENT_KINDS = ('payment', 'sale', 'exchange',
               'regional_real_economy')


def _percentile(values, q):
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(q * len(ordered))))
    return ordered[idx]


def compute_q6(root):
    root = Path(root)
    import run as run_module
    w, _plan = run_module.load(root)
    cfg = w.get('law_id', {})

    payments = []
    sales = 0
    exchange_by_activity = Counter()
    measure = Counter()
    trade = Counter()
    for event in n9a_axes._iter_events(root, EVENT_KINDS):
        kind = event.get('kind')
        if kind == 'payment':
            payments.append(event)
        elif kind == 'sale':
            sales += 1
        elif kind == 'exchange':
            exchange_by_activity[event.get('activity')] += 1
        elif kind == 'regional_real_economy':
            for field in ('need', 'affordable', 'consumed', 'unmet'):
                measure[field] += event.get(field, 0)
            for field in ('trade_volume_out', 'trade_realized_out',
                          'trade_volume_in', 'trade_realized_in'):
                trade[field] += event.get(field, 0)

    out = {'condition': dict(cfg),
           'background_strength': w.get('background_strength')}

    # --- operation checks (preregistration section 5.3) -------------
    check = {}
    bg_purchase = [e for e in payments
                   if e.get('reason') in BG_PURCHASE_REASONS]
    living_to_bg = [e for e in payments
                    if e.get('reason') == LIVING_COST_REASON
                    and e.get('payee') == BG]
    living_to_actors = [e for e in payments
                        if e.get('reason') == LIVING_COST_REASON
                        and e.get('payee') != BG]
    if cfg.get('bothstop') or cfg.get('internal'):
        check['bg_purchase_payments'] = len(bg_purchase)
        check['bg_purchase_cents'] = sum(e.get('cents', 0)
                                         for e in bg_purchase)
    if cfg.get('bothstop'):
        check['living_cost_to_bg_payments'] = len(living_to_bg)
        check['living_cost_to_bg_cents'] = sum(
            e.get('cents', 0) for e in living_to_bg)
        check['living_cost_to_actor_payments'] = len(living_to_actors)
    if cfg.get('internal'):
        check['living_cost_to_actor_payments'] = len(living_to_actors)
        check['living_cost_to_actor_cents'] = sum(
            e.get('cents', 0) for e in living_to_actors)
        check['living_cost_to_bg_cents'] = sum(
            e.get('cents', 0) for e in living_to_bg)
    if cfg.get('noprof'):
        import law_id
        excluded = [k for k, a in w['actors'].items()
                    if a.get('alive', a.get('active', True))
                    and law_id.industry_of(a)
                    == law_id.EXCLUDED_INDUSTRY]
        check['excluded_industry_actors_at_end'] = len(excluded)
        check['excluded_actors_at_creation'] = cfg.get(
            'excluded_actors')
    if cfg.get('notrade'):
        check['sale_events'] = sales
        check['sale_payments'] = sum(
            1 for e in payments if e.get('reason') == SALE_REASON)
        check['exchange_events_by_activity'] = dict(
            exchange_by_activity)
    out['operation_check'] = check or None

    # --- (b) recipient distribution ---------------------------------
    if cfg.get('internal'):
        import law_id
        received = Counter()
        for e in living_to_actors:
            received[e.get('payee')] += e.get('cents', 0)
        by_industry = Counter()
        for k, cents in received.items():
            a = w['actors'].get(k)
            by_industry[law_id.industry_of(a) if a else 'unknown'] \
                += cents
        amounts = sorted(received.values(), reverse=True)
        total_received = sum(amounts)
        top_n = max(1, -(-len(amounts) // 10)) if amounts else 0
        out['internal_recipients'] = {
            'recipients': len(received),
            'total_cents': total_received,
            'by_industry_cents': dict(by_industry),
            'top_decile_share': (round(sum(amounts[:top_n])
                                       / total_received, 6)
                                 if total_received else None),
            'median_cents': (statistics.median(amounts)
                             if amounts else None),
        } if payments else None
    else:
        out['internal_recipients'] = None

    # --- three-way measure and trade split ---------------------------
    if measure:
        need = measure['need']
        affordable = measure['affordable']
        consumed = measure['consumed']
        out['measure_split'] = {
            'need': need, 'affordable': affordable,
            'consumed': consumed,
            'purchasing_power_shortfall': need - affordable,
            'supply_shortfall': affordable - consumed,
            'total_unmet': need - consumed,
            'recorded_unmet': measure['unmet'],
        }
    else:
        out['measure_split'] = None
    out['trade_split'] = dict(trade) if trade else None

    # --- accounting structure ---------------------------------------
    flows = w.get('background_flows', {})
    if flows:
        by_reason = {}
        net = 0
        for row in flows.values():
            net += row.get('out', 0) - row.get('in', 0)
            for reason, tag in row.get('by_reason', {}).items():
                agg = by_reason.setdefault(reason, {'in': 0, 'out': 0})
                agg['in'] += tag.get('in', 0)
                agg['out'] += tag.get('out', 0)
        stocks = [v for k, v in w['money'].items() if k != BG]
        total_stock = sum(stocks)
        ordered = sorted(stocks, reverse=True)
        top_n = max(1, -(-len(ordered) // 10)) if ordered else 0
        amounts = [e.get('cents', 0) for e in payments]
        out['accounting'] = {
            'net_bg_inflow_to_actors': net,
            'by_reason': by_reason,
            'bg_balance': w['money'].get(BG),
            'identity_bg_balance_eq_minus_net': (
                w['money'].get(BG) == -net),
            'final_stocks': {
                'actors': len(stocks),
                'total_cents': total_stock,
                'zero_balance_share': (round(
                    sum(1 for v in stocks if v == 0) / len(stocks), 6)
                    if stocks else None),
                'top_decile_share': (round(
                    sum(ordered[:top_n]) / total_stock, 6)
                    if total_stock else None),
            },
            'payment_cents_percentiles': {
                'p50': _percentile(amounts, 0.5),
                'p90': _percentile(amounts, 0.9),
                'p99': _percentile(amounts, 0.99),
            } if amounts else None,
        }
    else:
        out['accounting'] = None

    # --- industry snapshot -------------------------------------------
    history = w.get('market_history') or []
    if history:
        out['industries'] = {
            region: {ind: {k: row.get(k) for k in
                           ('output', 'planned', 'price', 'supply')}
                     for ind, row in m.get('industries', {}).items()}
            for region, m in history[-1].items()
        }
    else:
        out['industries'] = None

    out['population'] = {
        'actors_at_end': len(w['actors']),
        'population_history_last': (w['population_history'][-1]
                                    if w.get('population_history')
                                    else None),
    }
    return out


def compute_all(root):
    return {'axes': n9a_axes.compute_axes(root), 'q6': compute_q6(root)}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    parser.add_argument('--label')
    args = parser.parse_args(argv)
    result = compute_all(args.run)
    out = {'run': str(args.run), 'label': args.label, **result}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
