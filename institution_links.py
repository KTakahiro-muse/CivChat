"""Cross-cutting transitions, inheritance and lineage (N11).

Design: next-package design sections 8.3 and 8.7, plan section 1.7,
unit N11. Inheritance gets no slot of its own: it is one
cross-cutting conditional state transition among others, spanning
all slots at once.

Cross transitions. A rule is a record {condition, operations}. The
condition language is a shared condition formula over slot state:

    {'all': [{'slot': s, 'equals': value} |
             {'slot': s, 'ref': other_slot} |
             {'member': actor} |
             {'holder': right_name, 'is': actor}]}

'ref' reads another slot's current choice, so conditions can relate
slots to each other. Operations execute atomically (ledger #68):
every operation is validated first; if any fails, none is applied
and the execution is recorded as 'rejected' with the reason.
Operations:

    {'op': 'set_slot', 'slot': s, 'choice': c, 'params': {...}}
    {'op': 'transfer_asset', 'from': a, 'to': b, 'amount': cents}
    {'op': 'grant_right', 'holder': a, 'right': name}
    {'op': 'revoke_right', 'holder': a, 'right': name}
    {'op': 'impose_duty', 'holder': a, 'duty': name}
    {'op': 'drop_duty', 'holder': a, 'duty': name}

Slot writes do not overwrite N10's derived expression: they land in
this module's override layer, and effective_expression() reads
derivation + overrides.

Inheritance is a preset rule kind: when a holder dies, the sweep
runs the institution's inheritance rule, whose operations move the
deceased's assets, rights (e.g. record access) and duties (e.g.
management) to the successor in a single transition -- the chain of
section 8.7, expressed without dues, an account vote or a standing
ballot.

Lineage is a DAG: {child, parents: [...], kind, period} with
multiple parents allowed (merges). Ancestors are read by transitive
closure.

Legitimacy is three separate record kinds -- genealogical
continuity, procedural validity, social acceptance (ledger #69) --
each with its own record and read functions. There is deliberately
no world-level legitimacy verdict in the base layer: nothing here
answers "is this institution legitimate" as one judgment.

Survival of records vs survival of institutions (this unit's design
decision, recorded in the plan section 4): the two are separated.
Lineage and legitimacy records outlive a dissolved institution and
stay readable; the current "an institution survives while its
records do" behaviour is not frozen as the specification.
"""

import institution_slots

VERSION = 1

LEGITIMACY_KINDS = ('genealogical', 'procedural', 'social')

_OPS = ('set_slot', 'transfer_asset', 'grant_right', 'revoke_right',
        'impose_duty', 'drop_duty')


def configure(w, on=True):
    if on:
        if not institution_slots.enabled(w):
            raise ValueError(
                'institution_links requires institution_slots '
                '(transitions operate over slot state)')
        w['institution_links_version'] = VERSION
        w.setdefault('institution_links', {
            'version': VERSION, 'rules': [], 'executions': [],
            'rights': {}, 'duties': {}, 'slot_overrides': {},
            'lineage': [],
            'legitimacy': {kind: [] for kind in LEGITIMACY_KINDS},
            'seq': 0, 'inheritance_seen': []})
    else:
        w.pop('institution_links_version', None)


def enabled(w):
    return w.get('institution_links_version', 0) >= VERSION \
        and institution_slots.enabled(w)


def _state(w):
    return w['institution_links']


# --- slot state ----------------------------------------------------------------

def effective_expression(w, g):
    expression = institution_slots.describe(w, g)
    overrides = _state(w)['slot_overrides'].get(g_id(w, g), {})
    for slot, row in overrides.items():
        expression[slot] = {'choice': row['choice'],
                            'params': dict(row.get('params', {}))} \
            if slot != 'scope' else dict(row)
    return expression


def g_id(w, g):
    for rid, other in w.get('institutions', {}).items():
        if other is g:
            return rid
    return None


def slot_choice(w, g, slot):
    return effective_expression(w, g)[slot].get('choice')


# --- rights and duties -----------------------------------------------------------

def rights_of(w, actor):
    return list(_state(w)['rights'].get(actor, []))


def duties_of(w, actor):
    return list(_state(w)['duties'].get(actor, []))


# --- conditions --------------------------------------------------------------------

def evaluate_condition(w, g, condition):
    if not condition:
        return True
    for clause in condition.get('all', []):
        if 'slot' in clause:
            value = slot_choice(w, g, clause['slot'])
            if 'ref' in clause:
                if value != slot_choice(w, g, clause['ref']):
                    return False
            elif value != clause.get('equals'):
                return False
        elif 'member' in clause:
            if clause['member'] not in g.get('members', []):
                return False
        elif 'holder' in clause:
            # {'holder': right_name, 'is': actor}: actor holds the
            # named right.
            if clause['holder'] not in _state(w)['rights'].get(
                    clause.get('is'), []):
                return False
    return True


# --- transitions ---------------------------------------------------------------------

def _validate_op(w, g, op):
    kind = op.get('op')
    if kind not in _OPS:
        return f'unknown op: {kind!r}'
    if kind == 'set_slot':
        if op.get('slot') not in institution_slots.SLOTS:
            return f'unknown slot: {op.get("slot")!r}'
    elif kind == 'transfer_asset':
        if op['amount'] < 0:
            return 'negative amount'
        if w['money'].get(op['from'], 0) < op['amount']:
            return 'insufficient funds'
    elif kind in ('grant_right', 'impose_duty'):
        if op['holder'] not in w.get('actors', {}):
            return f'unknown holder: {op["holder"]!r}'
    return None


def _apply_op(w, g, rid, op):
    kind = op['op']
    state = _state(w)
    if kind == 'set_slot':
        overrides = state['slot_overrides'].setdefault(rid, {})
        if op['slot'] == 'scope':
            overrides['scope'] = {'kind': op.get('kind', 'members')}
        else:
            overrides[op['slot']] = {'choice': op['choice'],
                                     'params': dict(op.get('params', {}))}
    elif kind == 'transfer_asset':
        w['money'][op['from']] -= op['amount']
        w['money'][op['to']] = w['money'].get(op['to'], 0) + op['amount']
    elif kind == 'grant_right':
        held = state['rights'].setdefault(op['holder'], [])
        if op['right'] not in held:
            held.append(op['right'])
    elif kind == 'revoke_right':
        held = state['rights'].get(op['holder'], [])
        if op['right'] in held:
            held.remove(op['right'])
    elif kind == 'impose_duty':
        held = state['duties'].setdefault(op['holder'], [])
        if op['duty'] not in held:
            held.append(op['duty'])
    elif kind == 'drop_duty':
        held = state['duties'].get(op['holder'], [])
        if op['duty'] in held:
            held.remove(op['duty'])


def execute_transition(w, rid, operations, cause='manual'):
    """Validate all, then apply all (atomic). The execution is
    recorded either way."""
    if not enabled(w):
        return None
    state = _state(w)
    g = w['institutions'][rid]
    reason = None
    for op in operations:
        reason = _validate_op(w, g, op)
        if reason is not None:
            break
    state['seq'] += 1
    record = {'id': f'transition:{state["seq"]}', 'institution': rid,
              'period': w['period'] + 1, 'cause': cause,
              'operations': [dict(op) for op in operations],
              'outcome': 'applied' if reason is None else 'rejected',
              'reason': reason}
    if reason is None:
        for op in operations:
            _apply_op(w, g, rid, op)
    state['executions'].append(record)
    return record


def register_rule(w, rid, condition, operations, kind='custom',
                  successor=None):
    if not enabled(w):
        raise ValueError('institution links are not enabled')
    state = _state(w)
    state['seq'] += 1
    rule = {'id': f'rule:{state["seq"]}', 'institution': rid,
            'kind': kind, 'condition': condition,
            'operations': operations, 'successor': successor,
            'period': w['period'] + 1}
    state['rules'].append(rule)
    return rule


def run_rules(w, rid, cause='rule'):
    """Run every registered rule of one institution whose condition
    currently holds."""
    if not enabled(w):
        return []
    g = w['institutions'][rid]
    made = []
    for rule in _state(w)['rules']:
        if rule['institution'] != rid or rule['kind'] == 'inheritance':
            continue
        if evaluate_condition(w, g, rule['condition']):
            made.append(execute_transition(w, rid, rule['operations'],
                                           cause=rule['id']))
    return made


# --- inheritance -----------------------------------------------------------------------

def inheritance_operations(w, rid, deceased, successor):
    """The inheritance chain as one operation list: the deceased's
    institution-account share, rights and duties move together."""
    state = _state(w)
    g = w['institutions'][rid]
    ops = []
    share = w['money'].get(g['account'], 0)
    if share > 0:
        ops.append({'op': 'transfer_asset', 'from': g['account'],
                    'to': successor, 'amount': share})
    for right in state['rights'].get(deceased, []):
        ops.append({'op': 'revoke_right', 'holder': deceased,
                    'right': right})
        ops.append({'op': 'grant_right', 'holder': successor,
                    'right': right})
    for duty in state['duties'].get(deceased, []):
        ops.append({'op': 'drop_duty', 'holder': deceased, 'duty': duty})
        ops.append({'op': 'impose_duty', 'holder': successor,
                    'duty': duty})
    return ops


def inheritance_sweep(w, rng, log, api):
    if not enabled(w):
        return []
    state = _state(w)
    made = []
    for rule in list(state['rules']):
        if rule['kind'] != 'inheritance':
            continue
        rid = rule['institution']
        g = w.get('institutions', {}).get(rid)
        if g is None:
            continue
        holders = set(state['rights']) | set(state['duties'])
        for deceased in sorted(holders):
            if deceased in state['inheritance_seen']:
                continue
            actor = w['actors'].get(deceased)
            if actor is None or actor.get('alive', True):
                continue
            if not state['rights'].get(deceased) \
                    and not state['duties'].get(deceased):
                continue
            successor = rule.get('successor')
            if successor is None or successor == deceased \
                    or not w['actors'].get(successor, {}).get('alive', True):
                successor = next(
                    (m for m in sorted(g.get('members', []))
                     if m != deceased
                     and w['actors'].get(m, {}).get('alive', True)), None)
            state['inheritance_seen'].append(deceased)
            if successor is None:
                continue
            ops = inheritance_operations(w, rid, deceased, successor)
            if ops:
                made.append(execute_transition(w, rid, ops,
                                               cause='inheritance'))
                record_lineage(w, successor, [deceased], 'inherit')
    return made


# --- lineage -----------------------------------------------------------------------------

def record_lineage(w, child, parents, kind):
    if not enabled(w):
        return None
    row = {'child': child, 'parents': list(parents), 'kind': kind,
           'period': w['period'] + 1}
    _state(w)['lineage'].append(row)
    return row


def ancestors(w, node):
    parents = {}
    for row in _state(w)['lineage']:
        parents.setdefault(row['child'], []).extend(row['parents'])
    seen = []
    queue = list(parents.get(node, []))
    while queue:
        current = queue.pop(0)
        if current in seen:
            continue
        seen.append(current)
        queue.extend(parents.get(current, []))
    return seen


# --- legitimacy (three separate records; no combined verdict) -----------------------------

def record_legitimacy(w, institution, kind, basis):
    if kind not in LEGITIMACY_KINDS:
        raise ValueError(f'unknown legitimacy kind: {kind!r}')
    if not enabled(w):
        return None
    row = {'institution': institution, 'basis': basis,
           'period': w['period'] + 1}
    _state(w)['legitimacy'][kind].append(row)
    return row


def legitimacy_records(w, kind, institution=None):
    if kind not in LEGITIMACY_KINDS:
        raise ValueError(f'unknown legitimacy kind: {kind!r}')
    rows = _state(w)['legitimacy'][kind] if enabled(w) else []
    if institution is None:
        return list(rows)
    return [r for r in rows if r['institution'] == institution]


def season_end(w, rng, log, api):
    if not enabled(w):
        return {}
    made = inheritance_sweep(w, rng, log, api)
    return {'inheritances': len(made)}
