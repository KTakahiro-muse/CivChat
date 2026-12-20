"""Execution cost as in-world gas (N13).

Design: next-package design section 8.5 and plan section 1.7, unit
N13. The complexity of running a procedure is counted as
consumption of in-world resources: the members' time and the
institution's archive capacity.

Metering attaches to basic operations actually performed -- never
to the number of fields a record has, and never to a declared
complexity (ledger #72). One basic operation is one row recorded
this period by the machinery itself:

  * a governance motion proposed this period,
  * a stance version appended this period,
  * an enforcement record written this period (P7),
  * a cross-cutting transition executed this period (N11).

One operation is one gas unit. The in-world consumption is units x
influence, where influence is a quasi-parameter (ledger #73):
registered in the fixed-layer catalog through quasi_parameters
(so its value and changes land in the experiment-condition record,
design 6.1), and mirrored in this module's param_history as an
intervention trace (design 6.6). Influence zero is the control
condition of the separation proposal: the meter records, nothing is
charged, and behaviour is exactly the conventional one.

Charges: the time part is drawn from the institution members'
hours, shared in sorted order; the archive part accumulates on a
per-institution consumption counter. The machine-side execution
budget is a separate technical constraint, not gas: when a period's
operation count exceeds op_cap, metering for that period is
recorded as truncated ('budget_exceeded') and the world runs on.

Carryover (N13 fix, external audit round 2, finding 1): a
season-end draw alone would never bite, because engine.begin
resets every living actor's hours at the next season boundary,
before any behaviour reads them. The whole-hour charge is
therefore recorded as a per-institution deficit, and begin()
below -- wired into engine.begin immediately after the reset --
draws it from the institution's then-current members, so the
charge bites for exactly one season. Whatever cannot be covered
at that boundary stays in the deficit and carries to later
seasons. The deficit is an obligation in hours, already
converted at charge time; later influence changes do not
rescale it. A dissolved institution's deficit stays on record,
like its budget counters.

Single draw and fraction carryover (external review 2026-12-20,
finding 8): metering no longer draws hours itself -- the deficit
drawn at the next begin is the only draw, and the meter row's
'charged_hours' is that deficit amount, so the record no longer
shows the same hours twice under two names (the old row carried
both 'charged_hours' for the erased season-end draw and
'carried_hours' for the deficit). And the sub-hour fraction of
a period's gas is no longer truncated away each period: it
accumulates in a per-institution fraction carry, so operations
whose gas is below one hour in a single period still charge
once the accumulated fraction reaches a whole hour.
"""

VERSION = 1

OP_KINDS = ('motion', 'stance_version', 'enforcement', 'transition')


def configure(w, on=True, influence=0.0, op_cap=None):
    if on:
        state = w.setdefault('execution_gas', {
            'version': VERSION,
            'params': {'influence': 0.0, 'op_cap': None},
            'param_history': [], 'meters': [], 'budgets': {}})
        w['execution_gas_version'] = VERSION
        params = state['params']
        if influence != params['influence'] or op_cap != params['op_cap']:
            state['param_history'].append({
                'period': w['period'] + 1,
                'before': dict(params),
                'after': {'influence': influence, 'op_cap': op_cap}})
            params['influence'] = influence
            params['op_cap'] = op_cap
    else:
        w.pop('execution_gas_version', None)


def enabled(w):
    return w.get('execution_gas_version', 0) >= VERSION


def _state(w):
    return w['execution_gas']


def count_operations(w, rid, g, period):
    counts = {kind: 0 for kind in OP_KINDS}
    counts['motion'] = sum(1 for m in g.get('motions', [])
                           if m.get('period') == period)
    for chain in (g.get('stances') or {}).values():
        counts['stance_version'] += sum(
            1 for v in chain['versions'] if v['period'] == period)
    tools = w.get('constraint_tools')
    if tools:
        counts['enforcement'] = sum(
            1 for r in tools['enforcements']
            if r['institution'] == rid and r['period'] == period)
    links = w.get('institution_links')
    if links:
        counts['transition'] = sum(
            1 for r in links['executions']
            if r['institution'] == rid and r['period'] == period)
    return counts


def meter_period(w, rng, log, api):
    if not enabled(w):
        return {}
    state = _state(w)
    params = state['params']
    influence = params['influence']
    period = w['period'] + 1
    rows = []
    for rid in sorted(w.get('institutions', {})):
        g = w['institutions'][rid]
        counts = count_operations(w, rid, g, period)
        total = sum(counts.values())
        truncated = params['op_cap'] is not None and total > params['op_cap']
        if truncated:
            total = params['op_cap']
        gas = round(total * influence, 6)
        budget = state['budgets'].setdefault(
            rid, {'time_spent': 0.0, 'archive_used': 0})
        charged_hours = 0
        if gas > 0:
            # Time: whole hours are recorded as a deficit and drawn
            # once, by begin() after the next season boundary's
            # hours reset (a draw here would be erased by that
            # reset before any behaviour reads it). The sub-hour
            # fraction carries over per institution instead of
            # being truncated away each period.
            fractions = state.setdefault('fraction_carry', {})
            available = round(fractions.get(rid, 0.0) + gas, 6)
            charged_hours = int(available)
            fractions[rid] = round(available - charged_hours, 6)
            if charged_hours > 0:
                deficits = state.setdefault('deficits', {})
                deficits[rid] = deficits.get(rid, 0) + charged_hours
            budget['time_spent'] = round(budget['time_spent'] + gas, 6)
            budget['archive_used'] += counts['stance_version'] \
                + counts['transition']
        row = {'institution': rid, 'period': period, 'counts': counts,
               'operations': total, 'gas': gas,
               'charged_hours': charged_hours,
               'budget_exceeded': truncated}
        state['meters'].append(row)
        rows.append(row)
    return {'meters': rows}


def begin(w):
    """Apply outstanding deficits at the season boundary (N13 fix).

    Called from engine.begin immediately after the hours reset.
    Each institution's recorded deficit is drawn from its current
    living members, in sorted order, exactly as meter_period draws;
    the uncovered remainder stays in the deficit and carries to
    later seasons. Creates no state and consumes no randomness
    while no deficit is outstanding -- in particular at influence
    zero, where no deficit is ever recorded.
    """
    if not enabled(w):
        return {}
    deficits = (w.get('execution_gas') or {}).get('deficits')
    if not deficits:
        return {}
    applied = {}
    for rid in sorted(deficits):
        owed = deficits[rid]
        if owed <= 0:
            continue
        g = w.get('institutions', {}).get(rid)
        if g is None:
            continue
        members = sorted(m for m in g.get('members', [])
                         if w['actors'].get(m, {}).get('alive', True))
        idx = 0
        paid = 0
        while owed > 0 and members:
            member = members[idx % len(members)]
            actor = w['actors'][member]
            if actor.get('hours', 0) > 0:
                actor['hours'] -= 1
                owed -= 1
                paid += 1
            idx += 1
            if idx > 10000:  # pragma: no cover - safety stop
                break
        if paid:
            applied[rid] = paid
        if owed > 0:
            deficits[rid] = owed
        else:
            del deficits[rid]
    return {'deficits_applied': applied}


def season_end(w, rng, log, api):
    return meter_period(w, rng, log, api)
