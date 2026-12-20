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
slots to each other. Conditions are validated structurally when a
rule is registered, and a clause of an unknown shape never holds
(fail-closed): a mistyped condition makes the rule inert, never
unconditional. Operations execute atomically (ledger #68):
every operation is validated first -- against the cumulative
effect of the whole list, so two transfers that each fit the
balance but together overdraw it are rejected together -- and if
applying still fails midway, the touched state is rolled back.
If any operation fails, none is applied and the execution is
recorded as 'rejected' with the reason. Asset transfers move money
only between accounts that already exist in w['money'] (the same
existence contract as engine.pay): a transfer never creates an
account for an unknown holder. Operations:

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
runs the inheritance rule of each institution the deceased was
linked to (as a member or a recorded contributor), whose
operations move the deceased's share of the institution account --
the same weights as a dissolution settlement: recorded
contributions, or equal weights when none are recorded -- plus
their rights (e.g. record access) and duties (e.g. management) to
the successor in a single transition -- the chain of section 8.7,
expressed without dues, an account vote or a standing ballot. An
inheritance counts as done for an institution only once its
transition has been applied; a rejected or unresolvable
inheritance is retried on a later sweep, and lineage is recorded
only for applied inheritances.

Lineage is a DAG: {child, parents: [...], kind, period} with
multiple parents allowed (merges). Registrations that would close
a cycle (including a self-parent) are refused, so the recorded
graph stays acyclic. Ancestors are read by transitive closure.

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

import copy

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

def _validate_clause(clause):
    """Structural check of one condition clause. Returns an error
    string, or None when the clause has a known shape."""
    if not isinstance(clause, dict):
        return 'condition clause must be an object'
    keys = set(clause)
    if 'slot' in clause:
        if not keys <= {'slot', 'equals', 'ref'}:
            return f'unknown slot clause keys: {sorted(keys)!r}'
        if ('equals' in clause) == ('ref' in clause):
            return 'slot clause needs exactly one of equals / ref'
        if clause['slot'] not in institution_slots.SLOTS:
            return f'unknown slot: {clause["slot"]!r}'
        if 'ref' in clause \
                and clause['ref'] not in institution_slots.SLOTS:
            return f'unknown slot: {clause["ref"]!r}'
        return None
    if 'member' in clause:
        if keys != {'member'}:
            return f'unknown member clause keys: {sorted(keys)!r}'
        return None
    if 'holder' in clause:
        if keys != {'holder', 'is'}:
            return f'unknown holder clause keys: {sorted(keys)!r}'
        return None
    return f'unknown condition clause: {sorted(keys)!r}'


def _validate_condition(condition):
    """Structural check of a condition formula (None means the
    unconditional formula). Returns an error string or None."""
    if condition is None:
        return None
    if not isinstance(condition, dict):
        return 'condition must be an object'
    unknown = set(condition) - {'all'}
    if unknown:
        return f'unknown condition keys: {sorted(unknown)!r}'
    clauses = condition.get('all', [])
    if not isinstance(clauses, list):
        return 'condition all must be a list'
    for clause in clauses:
        error = _validate_clause(clause)
        if error is not None:
            return error
    return None


def evaluate_condition(w, g, condition):
    if not condition:
        return True
    if _validate_condition(condition) is not None:
        # Fail-closed: a formula of an unknown shape never holds,
        # so a mistyped condition cannot turn unconditional.
        return False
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

def _validate_op_structure(op):
    """State-independent checks: known kind, required fields
    present and well-typed. Returns an error string or None. This
    is what makes pre-validation complete: anything _apply_op
    would trip over structurally is caught here, before any
    operation is applied."""
    if not isinstance(op, dict):
        return 'operation must be an object'
    kind = op.get('op')
    if kind not in _OPS:
        return f'unknown op: {kind!r}'
    if kind == 'set_slot':
        if op.get('slot') not in institution_slots.SLOTS:
            return f'unknown slot: {op.get("slot")!r}'
        if op['slot'] != 'scope' and 'choice' not in op:
            return 'set_slot needs a choice'
        if 'params' in op and not isinstance(op['params'], dict):
            return 'set_slot params must be an object'
    elif kind == 'transfer_asset':
        for key in ('from', 'to', 'amount'):
            if key not in op:
                return f'transfer_asset needs {key}'
        if type(op['amount']) is not int:
            return 'amount must be an integer'
        if op['amount'] < 0:
            return 'negative amount'
        if op['from'] == op['to']:
            return 'self transfer'
    elif kind in ('grant_right', 'revoke_right'):
        if 'holder' not in op or 'right' not in op:
            return f'{kind} needs holder and right'
    elif kind in ('impose_duty', 'drop_duty'):
        if 'holder' not in op or 'duty' not in op:
            return f'{kind} needs holder and duty'
    return None


def _validate_op(w, g, op, money_delta=None):
    """State-dependent checks. money_delta carries the cumulative
    balance change of the transfers already validated from the
    same operation list, so a list is judged by its combined
    effect, not operation by operation against the pre-state."""
    error = _validate_op_structure(op)
    if error is not None:
        return error
    kind = op['op']
    if kind == 'transfer_asset':
        if op['from'] not in w['money']:
            return f'unknown account: {op["from"]!r}'
        if op['to'] not in w['money']:
            return f'unknown account: {op["to"]!r}'
        balance = w['money'][op['from']]
        if money_delta is not None:
            balance += money_delta.get(op['from'], 0)
        if balance < op['amount']:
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
    """Validate all, then apply all (atomic). Validation covers
    the cumulative effect of the whole list; if applying still
    fails midway, the touched state is rolled back before the
    execution is recorded, so a rejected transition never leaves
    a partial application behind. The execution is recorded
    either way."""
    if not enabled(w):
        return None
    state = _state(w)
    g = w['institutions'][rid]
    money_delta = {}
    reason = None
    for op in operations:
        reason = _validate_op(w, g, op, money_delta)
        if reason is not None:
            break
        if isinstance(op, dict) and op.get('op') == 'transfer_asset':
            money_delta[op['from']] = \
                money_delta.get(op['from'], 0) - op['amount']
            money_delta[op['to']] = \
                money_delta.get(op['to'], 0) + op['amount']
    state['seq'] += 1
    record = {'id': f'transition:{state["seq"]}', 'institution': rid,
              'period': w['period'] + 1, 'cause': cause,
              'operations': [dict(op) if isinstance(op, dict)
                             else {'invalid': repr(op)}
                             for op in operations],
              'outcome': 'applied' if reason is None else 'rejected',
              'reason': reason}
    if reason is None:
        snapshot = (dict(w['money']),
                    copy.deepcopy(state['slot_overrides']),
                    copy.deepcopy(state['rights']),
                    copy.deepcopy(state['duties']))
        try:
            for op in operations:
                _apply_op(w, g, rid, op)
        except Exception as exc:
            money, overrides, rights, duties = snapshot
            w['money'].clear()
            w['money'].update(money)
            state['slot_overrides'] = overrides
            state['rights'] = rights
            state['duties'] = duties
            record['outcome'] = 'rejected'
            record['reason'] = \
                f'apply failed: {type(exc).__name__}: {exc}'
    state['executions'].append(record)
    return record


def register_rule(w, rid, condition, operations, kind='custom',
                  successor=None):
    if not enabled(w):
        raise ValueError('institution links are not enabled')
    error = _validate_condition(condition)
    if error is not None:
        raise ValueError(f'invalid condition: {error}')
    for op in operations:
        error = _validate_op_structure(op)
        if error is not None:
            raise ValueError(f'invalid operation: {error}')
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

def _account_share(w, g, deceased):
    """The deceased's share of the institution account, with the
    same weights as a dissolution settlement (governance.close):
    recorded contributions, or equal weights when none are
    recorded. Zero when the deceased is neither a member nor a
    recorded contributor."""
    from real_economy import distribute
    balance = w['money'].get(g['account'], 0)
    if balance <= 0:
        return 0
    candidates = set(g.get('members', [])) \
        | set(g.get('contributions', {}))
    weights = {k: g.get('contributions', {}).get(k, 0)
               for k in candidates}
    if not sum(weights.values()):
        weights = {k: 1 for k in candidates}
    return distribute(balance, weights).get(deceased, 0)


def inheritance_operations(w, rid, deceased, successor):
    """The inheritance chain as one operation list: the deceased's
    institution-account share, rights and duties move together."""
    state = _state(w)
    g = w['institutions'][rid]
    ops = []
    share = _account_share(w, g, deceased)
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


def _living_actor(w, actor_id):
    """A usable successor must be a registered actor who is
    alive; an unknown id is not treated as a living person."""
    return actor_id is not None \
        and actor_id in w.get('actors', {}) \
        and w['actors'][actor_id].get('alive', True)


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
        # Only the dead linked to this institution are its
        # concern: rights and duties carry no institution id, so
        # membership or a recorded contribution is the link. The
        # candidates are holders plus the linked, so a member who
        # held nothing but a share of the account is still
        # inherited from.
        linked = set(g.get('members', [])) \
            | set(g.get('contributions', {}))
        holders = set(state['rights']) | set(state['duties'])
        for deceased in sorted(holders | linked):
            if deceased not in linked:
                continue
            # Seen is per (institution, deceased). Entries written
            # by the older deceased-only keying are honoured as
            # covering marks, so an already-settled inheritance is
            # never paid out twice after an upgrade.
            if deceased in state['inheritance_seen'] \
                    or [rid, deceased] in state['inheritance_seen']:
                continue
            actor = w['actors'].get(deceased)
            if actor is None or actor.get('alive', True):
                continue
            successor = rule.get('successor')
            if successor == deceased \
                    or not _living_actor(w, successor):
                successor = next(
                    (m for m in sorted(g.get('members', []))
                     if m != deceased and _living_actor(w, m)), None)
            if successor is None:
                continue
            ops = inheritance_operations(w, rid, deceased, successor)
            if not ops:
                continue
            record = execute_transition(w, rid, ops,
                                        cause='inheritance')
            if record is None or record['outcome'] != 'applied':
                # Not settled: leave it unseen so a later sweep
                # can retry, and record no lineage for it.
                continue
            state['inheritance_seen'].append([rid, deceased])
            made.append(record)
            record_lineage(w, successor, [deceased], 'inherit')
    return made


# --- lineage -----------------------------------------------------------------------------

def record_lineage(w, child, parents, kind):
    """Append a lineage row, or return None without recording
    when the row would close a cycle (a node as its own parent,
    or a parent whose ancestors already include the child): the
    lineage is a DAG, and registration is where that is kept."""
    if not enabled(w):
        return None
    parents = list(parents)
    if child in parents:
        return None
    for parent in parents:
        if child in ancestors(w, parent):
            return None
    row = {'child': child, 'parents': parents, 'kind': kind,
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
