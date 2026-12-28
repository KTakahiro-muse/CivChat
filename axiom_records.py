"""Axiom-inspection additional records (C-0, axiom_record_version=2).

Observation only, following decision_trace.py: recording never calls
rng, engine.log, or any judgement code, and nothing in the simulation
reads w['axiom_records'] back. Enabling the layer therefore cannot
change a trajectory; it only aggregates material that the existing
mechanisms compute and discard:

- choice aggregates (B02/B03/B04/B07): per actor and site
  (purchase / life_goal / activity), pairs of chosen vs unchosen
  alternatives, presented pairs, no-choice counts by closed category,
  and regret aggregates. The aggregate tables are the record of
  record; raw choices are kept only as a deterministic 1/64 sample
  (hash of actor/period/site), capped at 100,000 rows per run.
- contract offers (B08): every credit_sale / cash_loan issue attempt
  counted by kind, term and outcome. The current code has no path
  where a party is offered terms and refuses (issue/cash_loan either
  establish the contract or return False on a gate), so
  refused_by_party is expected to stay at zero; blocked_by_rule is
  the world_laws.credit_allows gate and infeasible_other is every
  other gate.
- version 2 (observation run 2026-12-28, record design sections
  1-3): feasibility-split presented pairs and occasion denominators
  (B03), individual-unit purchase regret (B07), loan offers (B08),
  and the media dues breakdown (section 3.3 of the preregistration:
  medium motions, votes, and per-period dues collection rows).
  Version 1 tables keep their shape. Purchase feasibility in the
  version 2 tables adds the buyer's cash at the start of the call
  to the version 1 willingness condition. The media breakdown is
  recorded by this layer, so it can be toggled independently of
  the media mechanism itself; it appears only when both --media
  (the mechanism) and --axiom-records (this layer) are enabled.
- holding changes (W03 use layer): every change to the three
  holding layers (owner_stock / inventory / borrowed) as an ordered
  event list, starting from an opening snapshot taken at the first
  begin() after enabling (which also covers warmup-grafted stock).
  Replaying the list must reproduce the final holdings.
- preference snapshots (B05): at each year boundary (period % 4 == 0,
  in begin), every actor's preferences (all items) and life.goal.

Activity choices are aggregated per actor-period: the alternatives
are the activity names attempted that period, the chosen set is the
names actually executed (several can execute; the mechanism is a
per-activity probability draw, not a single pick). Regret for the
activity site is max feasible probability minus max executed
probability, kept separate from the other sites as the design fixes.
"""

import hashlib

VERSION = 2
SITES = ('purchase', 'life_goal', 'activity')
CHOICE_RULES = {'purchase': 'uniform_random',
                'life_goal': 'argmax_score',
                'activity': 'threshold_draw'}
NONE_CATEGORIES = ('deferred', 'unaffordable', 'no_stock',
                   'infeasible_other')
CONTRACT_KINDS = ('credit_sale', 'cash_loan')
CONTRACT_RESULTS = ('accepted', 'refused_by_party', 'blocked_by_rule',
                    'infeasible_other')
LAYERS = ('owner_stock', 'inventory', 'borrowed')
HOLDING_REASONS = ('create', 'sale_out', 'sale_in', 'worn', 'borrow',
                   'return', 'background_deliver', 'other')
SAMPLE_DENOMINATOR = 64
SAMPLE_CAP = 100000


def enabled(w):
    return w.get('axiom_record_version', 0) >= 1


def _recording(w):
    return enabled(w) and _state(w).get('started', True)


def configure(w, on=True, started=True):
    if type(on) is not bool:
        raise ValueError('axiom records flag must be a bool')
    if on:
        w['axiom_record_version'] = VERSION
        state = _state(w)
        # started=False is the CLI path: nothing is recorded until
        # opening_holdings() runs at the first begin(), so warmup
        # grafting neither pollutes the aggregates nor double-counts
        # holdings against the opening snapshot.
        if not state.get('holding_opening_done'):
            state['started'] = started
    else:
        w.pop('axiom_record_version', None)


def _state(w):
    state = w.setdefault('axiom_records', {
        'version': VERSION,
        'choice_rules': dict(CHOICE_RULES),
        'choice_pairs': {},
        'choice_presented': {},
        'choice_none': {},
        'choice_regret': {},
        'samples': [],
        'sample_dropped': 0,
        'contract_offers': {},
        'contract_offers_by_actor': {},
        'holding_change': [],
        'holding_seq_period': None,
        'holding_seq': 0,
        'holding_opening_done': False,
        'preference_keys': None,
        'preference_snapshots': {},
        'pending_activity': {},
        'pending_activity_period': None,
        'started': True,
        'choice_presented_by_feasibility': {},
        'choice_occasions': {},
        'choice_regret_individual': {},
        'loan_offers': {},
        'media_breakdown': {'version': 1, 'motions': [],
                            'votes': [], 'periods': []},
    })
    # A world saved under version 1 gains the version 2 tables
    # empty; version 1 rows are never rewritten.
    for key, default in (
            ('choice_presented_by_feasibility', {}),
            ('choice_occasions', {}),
            ('choice_regret_individual', {}),
            ('loan_offers', {}),
            ('media_breakdown', {'version': 1, 'motions': [],
                                 'votes': [], 'periods': []})):
        state.setdefault(key, default)
    return state


def _period(w):
    # Event-period convention: during a running period p the events
    # carry p+1; at a ready boundary (configure / begin) the period
    # is the boundary itself.
    return w['period'] + 1 if w.get('phase') == 'running' else w['period']


# --- choice aggregates -------------------------------------------------------

def _sampled(actor, period, site):
    digest = hashlib.sha256(
        f'{actor}|{period}|{site}'.encode()).digest()
    return int.from_bytes(digest[:8], 'big') % SAMPLE_DENOMINATOR == 0


def record_choice(w, actor, site, alternatives, chosen,
                  none_category=None, decline_option=None,
                  outcome=None, individual_alternatives=None,
                  chosen_individual=None):
    """Aggregate one choice. alternatives: list of dicts with key,
    feasible, and optionally evaluation / price_cents / score /
    infeasible_category. chosen: a key, a list of keys (activity),
    or None."""
    if not _recording(w):
        return
    if site not in SITES:
        raise ValueError(f'unknown axiom choice site: {site!r}')
    state = _state(w)
    period = _period(w)
    # Collapse duplicate keys (e.g. several objects of one kind):
    # feasible if any instance is, evaluation is the best instance.
    by_key = {}
    for alt in alternatives:
        key = alt['key']
        row = by_key.get(key)
        if row is None:
            by_key[key] = dict(alt)
            continue
        if alt.get('feasible'):
            row['feasible'] = True
        if alt.get('feasible_v2', alt.get('feasible')):
            row['feasible_v2'] = True
        for field in ('evaluation', 'score'):
            value = alt.get(field)
            if value is not None and (row.get(field) is None
                                      or value > row[field]):
                row[field] = value
        if alt.get('price_cents') is not None and (
                row.get('price_cents') is None
                or alt['price_cents'] < row['price_cents']):
            row['price_cents'] = alt['price_cents']
    for row in by_key.values():
        row.setdefault('feasible_v2', bool(row.get('feasible')))
    alts = list(by_key.values())
    keys = [alt['key'] for alt in alts]
    feasible = [alt for alt in alts if alt.get('feasible')]
    if chosen is None:
        chosen_keys = []
    elif isinstance(chosen, (list, tuple)):
        chosen_keys = [key for key in chosen if key in by_key]
    else:
        chosen_keys = [chosen] if chosen in by_key else []
    chosen_set = set(chosen_keys)

    presented = state['choice_presented']
    for i, x in enumerate(keys):
        for y in keys[i + 1:]:
            lo, hi = (x, y) if x < y else (y, x)
            row = presented.setdefault(
                f'{actor}|{site}|{lo}|{hi}', [0, 0, 0, 0, 0])
            row[0] += 1
            if lo in chosen_set:
                row[1] += 1
            if hi in chosen_set:
                row[2] += 1
            if not chosen_set:
                row[4] += 1
            elif lo not in chosen_set and hi not in chosen_set:
                row[3] += 1

    pairs = state['choice_pairs']
    unchosen = [alt['key'] for alt in feasible
                if alt['key'] not in chosen_set]
    for chosen_key in chosen_keys:
        for other in unchosen:
            row = pairs.setdefault(
                f'{actor}|{site}|{chosen_key}|{other}',
                [0, period, period])
            row[0] += 1
            row[2] = period

    if not chosen_set and len(feasible) >= 2:
        category = none_category or 'infeasible_other'
        if category not in NONE_CATEGORIES:
            raise ValueError(f'unknown no-choice category: {category!r}')
        presented_keys = ','.join(sorted(alt['key'] for alt in feasible))
        key = f'{actor}|{site}|{category}|{presented_keys}'
        state['choice_none'][key] = state['choice_none'].get(key, 0) + 1

    evaluations = [alt['evaluation'] for alt in feasible
                   if alt.get('evaluation') is not None]
    chosen_evals = [by_key[key]['evaluation'] for key in chosen_keys
                    if by_key[key].get('evaluation') is not None]
    if evaluations and chosen_evals:
        best = max(evaluations)
        regret = best - max(chosen_evals)
        row = state['choice_regret'].setdefault(
            f'{actor}|{site}', [0, 0, 0.0, 0.0, 0])
        row[0] += 1
        if regret == 0:
            row[1] += 1
        row[2] += regret
        if regret > row[3]:
            row[3] = regret
        if best > 0 and regret > 0.1 * best:
            row[4] += 1

    # --- version 2 tables (B03 / B07) ---
    feasible_v2 = [alt for alt in alts if alt.get('feasible_v2')]
    presented_v2 = state['choice_presented_by_feasibility']
    for i, x in enumerate(keys):
        for y in keys[i + 1:]:
            lo, hi = (x, y) if x < y else (y, x)
            lo_feasible = bool(by_key[lo].get('feasible_v2'))
            hi_feasible = bool(by_key[hi].get('feasible_v2'))
            if lo_feasible and hi_feasible:
                pattern = 'both_feasible'
            elif lo_feasible:
                pattern = 'x_only'
            elif hi_feasible:
                pattern = 'y_only'
            else:
                pattern = 'neither'
            row = presented_v2.setdefault(
                f'{actor}|{site}|{lo}|{hi}|{pattern}',
                [0, 0, 0, 0, 0, period, period])
            row[0] += 1
            if lo in chosen_set:
                row[1] += 1
            if hi in chosen_set:
                row[2] += 1
            if not chosen_set:
                row[4] += 1
            elif lo not in chosen_set and hi not in chosen_set:
                row[3] += 1
            row[6] = period
    decline = decline_option or 'not_offered'
    if decline not in ('offered', 'not_offered'):
        raise ValueError(f'unknown decline option: {decline!r}')
    if outcome is None:
        if chosen_set:
            outcome = 'chosen'
        elif none_category in ('unaffordable', 'no_stock',
                               'infeasible_other'):
            outcome = none_category
        elif len(feasible_v2) >= 2 and decline == 'offered':
            outcome = 'deferred'
        else:
            outcome = 'none_other'
    if outcome not in ('chosen', 'deferred', 'unaffordable',
                       'no_stock', 'infeasible_other', 'none_other'):
        raise ValueError(f'unknown occasion outcome: {outcome!r}')
    bucket = ('zero' if not feasible_v2 else
              'one' if len(feasible_v2) == 1 else 'two_or_more')
    row = state['choice_occasions'].setdefault(
        f'{actor}|{site}|{bucket}|{decline}|{outcome}',
        [0, period, period])
    row[0] += 1
    row[2] = period
    individual = None
    if site == 'purchase' and individual_alternatives is not None:
        feasible_individuals = [
            alt for alt in individual_alternatives
            if alt.get('feasible_v2', alt.get('feasible'))
            and alt.get('evaluation') is not None]
        chosen_row = next(
            (alt for alt in individual_alternatives
             if alt.get('object') == chosen_individual), None)
        if feasible_individuals and chosen_row is not None \
                and chosen_row.get('evaluation') is not None:
            best_row = max(feasible_individuals,
                           key=lambda alt: alt['evaluation'])
            best = best_row['evaluation']
            chosen_eval = chosen_row['evaluation']
            regret = best - chosen_eval
            kinds = {alt['key'] for alt in feasible_individuals}
            count_bucket = (
                'one' if len(feasible_individuals) == 1 else
                'two' if len(feasible_individuals) == 2 else
                'three_to_five' if len(feasible_individuals) <= 5
                else 'six_or_more')
            kind_bucket = 'one' if len(kinds) == 1 else 'two_or_more'
            row = state['choice_regret_individual'].setdefault(
                f'{actor}|{count_bucket}|{kind_bucket}',
                [0, 0, 0.0, 0.0, 0, 0.0, 0.0])
            row[0] += 1
            if regret == 0:
                row[1] += 1
            row[2] += regret
            if regret > row[3]:
                row[3] = regret
            if best > 0 and regret > 0.1 * best:
                row[4] += 1
            row[5] += best
            row[6] += chosen_eval
            individual = {
                'chosen_object': chosen_individual,
                'chosen_price_cents': chosen_row.get('price_cents'),
                'chosen_evaluation': chosen_eval,
                'best_object': best_row.get('object'),
                'best_kind': best_row.get('key'),
                'best_evaluation': best,
                'feasible_individual_count':
                    len(feasible_individuals),
                'feasible_kind_count': len(kinds),
            }

    if _sampled(actor, period, site):
        if len(state['samples']) < SAMPLE_CAP:
            state['samples'].append({
                'version': VERSION, 'period': period, 'site': site,
                'actor': actor,
                'alternatives': [
                    {'key': alt['key'],
                     'price_cents': alt.get('price_cents'),
                     'score': alt.get('score',
                                      alt.get('evaluation')),
                     'feasible': bool(alt.get('feasible')),
                     'infeasible_category':
                         alt.get('infeasible_category')}
                    for alt in alts],
                'chosen': (chosen_keys[0] if len(chosen_keys) == 1
                           else chosen_keys or None),
                'none_category': (none_category
                                  if not chosen_set else None),
                'choice_rule': CHOICE_RULES[site],
                **(individual or {}),
            })
        else:
            state['sample_dropped'] += 1


def record_activity_attempt(w, actor, name, executed, feasible,
                            probability, cost, category=None):
    if not _recording(w):
        return
    state = _state(w)
    period = _period(w)
    if state['pending_activity_period'] not in (None, period):
        flush_activity(w)
    state['pending_activity_period'] = period
    rows = state['pending_activity'].setdefault(actor, {})
    row = rows.get(name)
    if row is None:
        rows[name] = {'key': name, 'feasible': bool(feasible),
                      'executed': bool(executed),
                      'evaluation': probability, 'score': probability,
                      'price_cents': cost,
                      'infeasible_category': category}
    else:
        row['feasible'] = row['feasible'] or bool(feasible)
        row['executed'] = row['executed'] or bool(executed)
        if probability is not None and (
                row['evaluation'] is None
                or probability > row['evaluation']):
            row['evaluation'] = row['score'] = probability


def flush_activity(w):
    if not enabled(w):
        return
    state = _state(w)
    pending = state['pending_activity']
    if not pending:
        state['pending_activity_period'] = None
        return
    state['pending_activity'] = {}
    state['pending_activity_period'] = None
    for actor in sorted(pending):
        rows = list(pending[actor].values())
        chosen = [row['key'] for row in rows if row['executed']]
        if chosen:
            outcome = 'chosen'
        elif any(row['feasible'] for row in rows):
            # Attempted and feasible, but the draw did not execute:
            # no decline option is offered at this site.
            outcome = 'none_other'
        elif any(row.get('infeasible_category') == 'unaffordable'
                 for row in rows):
            outcome = 'unaffordable'
        else:
            outcome = 'infeasible_other'
        record_choice(w, actor, 'activity', rows, chosen or None,
                      none_category='deferred' if not chosen else None,
                      outcome=outcome)


# --- contract offers -----------------------------------------------------------

def record_contract_offer(w, kind, term, result, cents, lender,
                          borrower, object_kind=None, units=1):
    if not _recording(w):
        return
    if result not in CONTRACT_RESULTS:
        raise ValueError(f'unknown contract offer result: {result!r}')
    if kind == 'loan':
        # B08 version 2: loan offers are recorded separately so the
        # version 1 contract denominator keeps its range. Units are
        # counted only when the loan was accepted (units lent).
        state = _state(w)
        period = _period(w)
        if term is None:
            term_bucket = 'no_fixed_term'
        elif term == 1:
            term_bucket = 'one'
        elif term in (2, 3):
            term_bucket = 'two_to_three'
        else:
            term_bucket = 'four_or_more'
        row = state['loan_offers'].setdefault(
            f'{lender}|{borrower}|{object_kind or "unknown"}|'
            f'{term_bucket}|{result}', [0, 0, period, period])
        row[0] += 1
        if result == 'accepted':
            row[1] += units
        row[3] = period
        return
    if kind not in CONTRACT_KINDS:
        return
    state = _state(w)
    amount = cents if type(cents) is int else 0
    row = state['contract_offers'].setdefault(
        f'{kind}|{term}|{result}', [0, 0])
    row[0] += 1
    row[1] += amount
    for actor, stance in ((lender, 'lender'), (borrower, 'borrower')):
        row = state['contract_offers_by_actor'].setdefault(
            f'{actor}|{stance}|{kind}|{term}|{result}', [0, 0])
        row[0] += 1
        row[1] += amount


# --- holding changes -----------------------------------------------------------

def record_holding(w, oid, layer, actor, delta, reason='other'):
    if not _recording(w) or not delta:
        return
    if layer not in LAYERS:
        raise ValueError(f'unknown holding layer: {layer!r}')
    if reason not in HOLDING_REASONS:
        raise ValueError(f'unknown holding reason: {reason!r}')
    state = _state(w)
    period = _period(w)
    if state['holding_seq_period'] != period:
        state['holding_seq_period'] = period
        state['holding_seq'] = 0
    state['holding_seq'] += 1
    state['holding_change'].append(
        [period, state['holding_seq'], oid, layer, actor, delta,
         reason])


def opening_holdings(w):
    """Snapshot current holdings once, as opening 'create' rows, so
    replaying holding_change from empty reproduces final holdings.
    Called at the first begin() after enabling."""
    if not enabled(w):
        return
    state = _state(w)
    if state['holding_opening_done']:
        return
    state['holding_opening_done'] = True
    state['started'] = True
    for oid in sorted(w.get('objects', {})):
        row = w['objects'][oid]
        if row.get('units'):
            record_holding(w, oid, 'owner_stock', row['owner'],
                           row['units'], 'create')
    for actor in sorted(w.get('actors', {})):
        a = w['actors'][actor]
        for layer, home in (('inventory', 'inventory'),
                            ('borrowed', 'borrowed_equipment')):
            for oid in sorted(a.get(home, {})):
                units = a[home][oid]
                if units:
                    record_holding(w, oid, layer, actor, units,
                                   'create')


def replay_holdings(state):
    """{(object, layer, actor): units} from holding_change rows."""
    totals = {}
    for _period_, _seq, oid, layer, actor, delta, _reason in \
            state.get('holding_change', []):
        key = (oid, layer, actor)
        totals[key] = totals.get(key, 0) + delta
    return {key: units for key, units in totals.items() if units}


def current_holdings(w):
    totals = {}
    for oid, row in w.get('objects', {}).items():
        if row.get('units'):
            totals[(oid, 'owner_stock', row['owner'])] = row['units']
    for actor, a in w.get('actors', {}).items():
        for layer, home in (('inventory', 'inventory'),
                            ('borrowed', 'borrowed_equipment')):
            for oid, units in a.get(home, {}).items():
                if units:
                    totals[(oid, layer, actor)] = units
    return totals


# --- preference snapshots (B05) -------------------------------------------------

def snapshot_preferences(w):
    """Year-boundary snapshot: every actor's preferences and goal.
    Called from engine.begin; records period % 4 == 0 once each."""
    if not enabled(w) or w['period'] % 4:
        return
    state = _state(w)
    key = str(w['period'])
    if key in state['preference_snapshots']:
        return
    actors = w.get('actors', {})
    if state['preference_keys'] is None:
        keys = set()
        for a in actors.values():
            keys.update(a.get('preferences', {}))
        state['preference_keys'] = sorted(keys)
    keys = state['preference_keys']
    snapshot = {}
    for actor in sorted(actors):
        a = actors[actor]
        preferences = a.get('preferences', {})
        goal = a.get('life', {}).get('goal') \
            if isinstance(a.get('life'), dict) else None
        snapshot[actor] = {
            'preferences': [round(preferences[k], 6)
                            if k in preferences else None
                            for k in keys],
            'goal': goal,
        }
    state['preference_snapshots'][key] = snapshot


# --- media dues breakdown (observation run 2026-12-28, section 3.3) ----------
#
# Observation only, like the rest of this layer: these functions
# read the world and append rows under
# w['axiom_records']['media_breakdown']; nothing reads them back.
# Holdings are inventory quantities of the designated object (the
# layer dues are paid from). kind/topic holder counts count members
# holding at least one unit of any object with the same kind/topic
# as the designated object, so the reach of a kind/topic-unit
# designation can be read before any such change is made.

def _medium_terms(value):
    """(object, dues_units) from a medium stance value, or
    (None, None). The settle designation wins; otherwise the first
    designation is named with dues_units None."""
    if not isinstance(value, dict) or value.get('type') != 'medium':
        return None, None
    content = value.get('content') or {}
    rows = content.get('designations') or []
    for row in rows:
        if 'settle' in (row.get('functions') or []):
            return row.get('object'), row.get('dues_units')
    if rows:
        return rows[0].get('object'), rows[0].get('dues_units')
    return None, None


def _holding_snapshot(w, members, oid):
    actors = w.get('actors', {})
    objects = w.get('objects', {})
    designated = objects.get(oid) or {}
    kind = designated.get('kind')
    topic = designated.get('topic')
    holders = 0
    distribution = [0, 0, 0]
    kind_holders = 0
    topic_holders = 0
    for k in members:
        inventory = actors.get(k, {}).get('inventory', {})
        qty = inventory.get(oid, 0)
        if qty:
            holders += 1
        distribution[0 if not qty else 1 if qty == 1 else 2] += 1
        same_kind = False
        same_topic = False
        for other, other_qty in inventory.items():
            if not other_qty:
                continue
            if other == oid:
                same_kind = same_topic = True
                continue
            row = objects.get(other) or {}
            if kind is not None and row.get('kind') == kind:
                same_kind = True
            if topic is not None and row.get('topic') == topic:
                same_topic = True
        kind_holders += bool(same_kind)
        topic_holders += bool(same_topic)
    return {
        'members': len(members),
        'holders': holders,
        'distribution': distribution,
        'kind_holders': kind_holders,
        'topic_holders': topic_holders,
    }


def record_medium_motion(w, rid, g, value):
    """One medium stance motion, with the member holdings at the
    moment the motion was proposed."""
    if not _recording(w):
        return
    oid, dues_units = _medium_terms(value)
    if oid is None and value.get('action') == 'repeal':
        import stances
        current = stances.current_stance(w, g, 'medium')
        if current is not None:
            oid, dues_units = _medium_terms(
                {'type': 'medium', 'content': current['content']})
    row = {
        'period': _period(w),
        'institution': rid,
        'action': value.get('action'),
        'object': oid,
        'dues_units': dues_units,
    }
    row.update(_holding_snapshot(w, list(g.get('members', [])), oid))
    _state(w)['media_breakdown']['motions'].append(row)


def record_medium_vote(w, rid, g, value, passed, yes, no):
    """One medium stance vote. A passed adopt/repeal takes effect
    in the same period, including under boundary application."""
    if not _recording(w):
        return
    oid, dues_units = _medium_terms(value)
    _state(w)['media_breakdown']['votes'].append({
        'period': _period(w),
        'institution': rid,
        'action': value.get('action'),
        'object': oid,
        'dues_units': dues_units,
        'passed': bool(passed),
        'yes': yes,
        'no': no,
    })


def record_medium_period(w, rid, g, oid, dues_units, members,
                         snapshot, medium_paid, cash_paid,
                         reasons):
    """One dues collection period for an institution whose medium
    stance states a dues rate. snapshot is _holding_snapshot taken
    before collection; reasons counts members who did not pay in
    the medium, by the closed categories of section 3.3.5."""
    if not _recording(w):
        return
    stock = g.get('medium_stock', {})
    row = {
        'period': _period(w),
        'institution': rid,
        'object': oid,
        'dues_units': dues_units,
        'medium_paid': len(medium_paid),
        'cash_paid': len(cash_paid),
        'unpaid_reasons': dict(reasons),
        'medium_stock': stock.get(oid, 0),
        'medium_stock_total': sum(stock.values()),
        'status': g.get('status', 'active'),
    }
    row.update(snapshot)
    _state(w)['media_breakdown']['periods'].append(row)


def record_medium_close(w, rid, g, status):
    """An institution with a medium stance merged or dissolved:
    the closing period, so per-period rows ending here are not
    read as missing collections."""
    if not _recording(w):
        return
    import stances
    current = stances.current_stance(w, g, 'medium')
    if current is None:
        return
    oid, dues_units = _medium_terms(
        {'type': 'medium', 'content': current['content']})
    members = list(g.get('members', []))
    row = {
        'period': _period(w),
        'institution': rid,
        'object': oid,
        'dues_units': dues_units,
        'able': 0,
        'medium_paid': 0,
        'cash_paid': 0,
        'unpaid_reasons': {'institution_merged_or_dissolved':
                           len(members)},
        'medium_stock': g.get('medium_stock', {}).get(oid, 0),
        'medium_stock_total': sum(g.get('medium_stock', {}).values()),
        'status': status,
    }
    row.update(_holding_snapshot(w, members, oid))
    _state(w)['media_breakdown']['periods'].append(row)


def medium_snapshot(w, members, oid, dues_units):
    """Holding snapshot for record_medium_period, taken before
    collection moves any stock. able counts members holding at
    least dues_units of the designated object at that moment."""
    snapshot = _holding_snapshot(w, members, oid)
    actors = w.get('actors', {})
    snapshot['able'] = sum(
        1 for k in members
        if actors.get(k, {}).get('inventory', {}).get(oid, 0)
        >= dues_units)
    return snapshot
