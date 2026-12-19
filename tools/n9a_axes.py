"""N9a preregistered observation axes (economic-form comparison).

The axis definitions are fixed by the preregistration document
(~/workspace/civchat/CivChat_N9a事前登録_2026-12-19.md section 2)
*before* the N9a runs exist, so that when the runs complete the
measurement runs mechanically:

    python tools/n9a_axes.py --run <run dir> [--label C0]

The script is observation-side only: it reads the final world and
the event journal of a finished run, consumes no RNG and changes
nothing. Each axis uses only data sources common to all conditions
(events and the final world). An axis whose data source does not
exist in a condition reports None ('not_computable') instead of
substituting another source (preregistration section 5).

Axes (preregistration section 2):
  medium_concentration   settlement events by denomination
                         (currency vs in kind); for the terms
                         condition, the background_terms delivered
                         totals are annexed.
  settlement_time        issue->settlement period distribution for
                         obligations, plus settlements after due.
  record_dependence      econ record layer counts, or 'no record
                         layer' for conditions without one.
  institution_dependence institutions alive per period, member
                         totals per period, governance motion count.
  exchange_range         exchange events by mode (in person = same
                         location, by mail = different location).
  transfer_composition   transfer events grouped as exchange / fee /
                         obligation settlement / other.
  issuance_concentration obligation issuances per issuer; the share
                         of the top 10% of issuers.
  institution_reversibility
                         dissolutions, stance repeals, mean lifespan
                         of dissolved institutions.

Event-kind mapping for transfer_composition (fixed here, as the
preregistration names the groups but not the kind mapping):
exchange = sale/background_sale/extension_sale events; fee =
payment events whose reason mentions a fee (手数料); obligation
settlement = contract_paid; other = the remaining payment events
plus contract_defaulted.
"""

import argparse
import json
import sqlite3
import statistics
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

SETTLEMENT_KINDS = ('payment', 'contract_paid')
TRANSFER_EXCHANGE_KINDS = ('sale', 'background_sale', 'extension_sale')
CONTRACT_KINDS = ('contract_issued', 'contract_paid',
                  'contract_defaulted')
INSTITUTION_KINDS = ('institution_founded', 'institution_dissolved',
                     'institution_motion')
ALL_KINDS = tuple(dict.fromkeys(
    SETTLEMENT_KINDS + TRANSFER_EXCHANGE_KINDS + CONTRACT_KINDS
    + INSTITUTION_KINDS + ('exchange',)))


def _iter_events(root, kinds):
    """Yield event payloads (dicts) for the given kinds, in journal
    order, following the established reader pattern (cold segments
    via event_archive, hot segments via the events view)."""
    import event_archive
    import event_journal
    from event_codec import decode
    path = root / 'events.sqlite'
    if not path.is_file():
        return
    wanted = set(kinds)
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro',
                         uri=True) as db:
        rows, _base = event_journal.lineage(
            db, (root / 'LATEST').read_text().strip())
        for _parent, segment, _first, _last in rows:
            cold = {}
            for kind in wanted:
                archived = event_archive.rows(root, db, segment,
                                              kind=kind)
                if archived is not None:
                    cold[kind] = [json.loads(x[3]) for x in archived]
            if cold:
                for kind in wanted:
                    yield from cold.get(kind, [])
                continue
            marks = ','.join('?' for _ in wanted)
            query = ('SELECT payload FROM events WHERE segment=? '
                     f'AND kind IN ({marks}) ORDER BY id')
            for (payload,) in db.execute(
                    query, [segment, *sorted(wanted)]):
                yield json.loads(decode(payload))


def _distribution(values):
    if not values:
        return None
    return {'count': len(values), 'min': min(values),
            'median': statistics.median(values),
            'max': max(values),
            'mean': round(statistics.fmean(values), 6)}


def compute_axes(root):
    root = Path(root)
    import run as run_module
    w, _plan = run_module.load(root)

    currency_settlements = 0
    currency_cents = 0
    inkind_settlements = 0
    inkind_cents = 0
    issued = {}
    durations = []
    settled_after_due = 0
    issuers = Counter()
    transfer = Counter()
    exchange_modes = Counter()
    founded_at = {}
    dissolved_at = {}
    motions = 0

    for event in _iter_events(root, ALL_KINDS):
        kind = event.get('kind')
        if kind == 'payment':
            currency_settlements += 1
            currency_cents += event.get('cents', 0)
            if '手数料' in (event.get('reason') or ''):
                transfer['fee'] += 1
            else:
                transfer['other'] += 1
        elif kind in TRANSFER_EXCHANGE_KINDS:
            transfer['exchange'] += 1
        elif kind == 'contract_issued':
            issued[event['contract']] = (event['period'],
                                         event.get('due'))
            issuers[event.get('actor')] += 1
        elif kind == 'contract_paid':
            transfer['obligation_settlement'] += 1
            category = event.get('category')
            if category == 'loan':
                inkind_settlements += 1
            else:
                currency_settlements += 1
                currency_cents += event.get('cents', 0)
            pair = issued.get(event.get('contract'))
            if pair is not None:
                start, due = pair
                durations.append(event['period'] - start)
                if due is not None and event['period'] > due:
                    settled_after_due += 1
        elif kind == 'contract_defaulted':
            transfer['other'] += 1
            pair = issued.get(event.get('contract'))
            if pair is not None:
                durations.append(event['period'] - pair[0])
        elif kind == 'exchange':
            exchange_modes[event.get('mode')] += 1
        elif kind == 'institution_founded':
            founded_at[event['institution']] = event['period']
        elif kind == 'institution_dissolved':
            dissolved_at[event['institution']] = event['period']
        elif kind == 'institution_motion':
            motions += 1

    axes = {}

    total_settlements = currency_settlements + inkind_settlements
    medium = None
    if total_settlements:
        medium = {
            'settlement_events': total_settlements,
            'currency_count': currency_settlements,
            'currency_share': round(
                currency_settlements / total_settlements, 6),
            'currency_cents': currency_cents,
            'in_kind_count': inkind_settlements,
            'in_kind_share': round(
                inkind_settlements / total_settlements, 6),
        }
        terms = w.get('background_terms_state')
        if terms:
            medium['background_terms'] = {
                'delivered_cents': terms.get('delivered_cents', 0),
                'delivered_units': terms.get('delivered_units', 0),
                'delivery_periods': len(
                    terms.get('period_cents', {}) or {}),
            }
    axes['medium_concentration'] = medium

    axes['settlement_time'] = {
        'issued': len(issued),
        'duration': _distribution(durations),
        'settled_after_due': settled_after_due,
        'unsettled_at_end': len(issued) - len(durations),
    } if issued else None

    if w.get('econ_record_version'):
        import econ_records
        axes['record_dependence'] = econ_records.counts(w)
    else:
        axes['record_dependence'] = None

    alive = {}
    count = 0
    timeline = sorted(
        [(p, 1) for p in founded_at.values()]
        + [(p, -1) for p in dissolved_at.values()])
    for period, delta in timeline:
        count += delta
        alive[period] = count
    members = {}
    for g in w.get('institutions', {}).values():
        for row in g.get('history', []):
            members[row['period']] = (members.get(row['period'], 0)
                                      + row['members'])
    axes['institution_dependence'] = {
        'institutions_alive_by_period': alive,
        'members_by_period_surviving': members,
        'governance_motions': motions,
    }

    total_exchange = sum(exchange_modes.values())
    axes['exchange_range'] = {
        'events': total_exchange,
        'same_location': exchange_modes.get('面会', 0),
        'same_location_share': (round(
            exchange_modes.get('面会', 0) / total_exchange, 6)
            if total_exchange else None),
        'different_location': exchange_modes.get('郵便', 0),
        'other_modes': {k: v for k, v in exchange_modes.items()
                        if k not in ('面会', '郵便')},
    } if total_exchange else None

    total_transfer = sum(transfer.values())
    axes['transfer_composition'] = {
        'events': total_transfer,
        'counts': dict(transfer),
        'shares': {k: round(v / total_transfer, 6)
                   for k, v in transfer.items()},
    } if total_transfer else None

    if issuers:
        counts = sorted(issuers.values(), reverse=True)
        top_n = max(1, -(-len(counts) // 10))
        axes['issuance_concentration'] = {
            'issuers': len(counts),
            'issuances': sum(counts),
            'top_decile_issuers': top_n,
            'top_decile_share': round(
                sum(counts[:top_n]) / sum(counts), 6),
        }
    else:
        axes['issuance_concentration'] = None

    repeals = 0
    for g in w.get('institutions', {}).values():
        for chain in (g.get('stances') or {}).values():
            if isinstance(chain, dict):
                repeals += sum(1 for v in chain.get('versions', [])
                               if v.get('action') == 'repeal')
    lifespans = [dissolved_at[rid] - founded_at[rid]
                 for rid in dissolved_at if rid in founded_at]
    axes['institution_reversibility'] = {
        'dissolutions': len(dissolved_at),
        'stance_repeals': repeals,
        'dissolved_mean_lifespan': (
            round(statistics.fmean(lifespans), 6) if lifespans
            else None),
        'surviving_at_end': len(w.get('institutions', {})),
    }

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
