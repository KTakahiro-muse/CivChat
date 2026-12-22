"""Life-course transitions, reputation and cohorts (P8, C + E).

Design: history package section 3.5; plan section 4 (P8 declaration
2026-12-19 and its hook addendum).

C (transition costs and history): changes of occupation, residence,
membership and faith are recorded on the person, with the cost
actually paid, via record_transition(). The hooks sit at the
existing change sites (community majority and migration,
institutions join/leave, names faith change) and are inert when the
flag is off: no record, no state change, no randomness. On top of
the record, this unit opens the occupation-change path itself:
occupation stops being assignment-only and becomes, rarely and at a
real cost, changeable (section 3.5 C).

E (reputation and inheritance): reputation is a belief about
another person, held on the recognition side as observer -> target
sufficient statistics (count and mean). A parent's reputation
becomes the child's prior initial value at majority, weighted by
the inheritance coefficient (a world parameter, default 0 = no
inheritance, in which case no entries are created at all), and the
prior's weight washes out as evidence about the child accumulates.
Nothing in this unit reads reputation back into decisions
(observation/existence separation); read-back paths are a later
unit's design matter.

Cohorts: a cohort is derived, not labelled -- a group of actors who
share strong recall references to the same events (design 3.5,
section 10-4 reservation: the strength threshold is a designer
default in this unit). recall_sharing() builds the sharing relation
from the world's own decision records and motion refs; cohorts()
and cohort_effect() are pure analysis functions over it.
"""

from collections import Counter

import sectors

KINDS = ('occupation', 'residence', 'membership', 'faith')

DEFAULTS = {
    # Per eligible adult per year; the pre-registered acceptance band
    # for the measured rate is 0.1%-2.0% per year (plan section 4).
    'occupation_annual_prob': 0.01,
    'occupation_change_cost_cents': 500,
    'occupation_min_age': 20,
    'reputation_inherit_coef': 0.0,
    'cohort_share_threshold': 2,
}


def configure(w, enabled=False, **params):
    if type(enabled) is not bool:
        raise ValueError('lifecourse_enabled must be a bool')
    unknown = set(params) - set(DEFAULTS)
    if unknown:
        raise ValueError(f'unknown lifecourse params: {sorted(unknown)}')
    w['lifecourse_enabled'] = enabled
    if params:
        w['lifecourse_params'] = dict(params)


def enabled(w):
    return w.get('lifecourse_enabled') is True


def params(w):
    merged = dict(DEFAULTS)
    merged.update(w.get('lifecourse_params', {}))
    return merged


# --- C: transition history -------------------------------------------------

def record_transition(w, actor_id, kind, from_value, to_value,
                      cost_cents=0):
    """Append one transition to the person's life-course history.

    Inert when the flag is off (returns False without touching
    state). The caller performs the change itself; this only
    records it, with the cost that was actually paid.
    """
    if not enabled(w):
        return False
    if kind not in KINDS:
        raise ValueError(f'unknown transition kind: {kind!r}')
    a = w['actors'].get(actor_id)
    if a is None:
        return False
    entry = {'kind': kind, 'from': from_value, 'to': to_value,
             'cost_cents': cost_cents, 'period': w['period'] + 1}
    a.setdefault('transitions', []).append(entry)
    stats = w.setdefault('lifecourse_stats', {})
    by_kind = stats.setdefault('by_kind', {})
    by_kind[kind] = by_kind.get(kind, 0) + 1
    if kind == 'occupation' and from_value is not None:
        by_period = stats.setdefault('occupation_changes', {})
        key = str(w['period'] + 1)
        by_period[key] = by_period.get(key, 0) + 1
    return True


def transitions_of(w, actor_id, kind=None):
    a = w['actors'].get(actor_id) or {}
    rows = a.get('transitions', [])
    if kind is None:
        return list(rows)
    return [row for row in rows if row['kind'] == kind]


# --- C: the occupation-change path -----------------------------------------

def occupation_sweep(w, rng, log, api):
    """Year-boundary occupation changes (rare, costly, paid).

    Eligible adults (age >= occupation_min_age) may move to another
    occupation present at their location, with probability
    occupation_annual_prob per year, paying
    occupation_change_cost_cents to the background; those who cannot
    pay do not change. Randomness uses the dedicated domain
    'lifecourse-occupation-v1' (rule 3-C).
    """
    if not enabled(w):
        return []
    if (w['period'] + 1) % 4 != 0:
        return []
    p = params(w)
    # The base rng is seeded by key only, so the stream is keyed per
    # period inside the dedicated domain (the codebase convention);
    # a fixed key would redraw the same actors every year.
    r = rng(w, f'lifecourse-occupation-v1:{w["period"] + 1}')
    actors = w['actors']
    out = []
    for k in sorted(actors):
        a = actors[k]
        if not api.live(a):
            continue
        if a.get('age', 0) < p['occupation_min_age']:
            continue
        if r.random() >= p['occupation_annual_prob']:
            continue
        targets = sorted({
            b.get('occupation') for b in actors.values()
            if b is not a and api.live(b)
            and b.get('location') == a.get('location')
            and b.get('occupation')
            and b.get('occupation') != a.get('occupation')})
        if not targets:
            continue
        target = r.choice(targets)
        cost = p['occupation_change_cost_cents']
        if cost and not api.pay(w, k, 'BACKGROUND', cost,
                                '職業変更の費用'):
            continue
        old = a.get('occupation')
        a['occupation'] = target
        # Industry is derived from the occupation (sectors.classify,
        # the same derivation sectors.begin uses at first sight);
        # leaving the stored value would keep allocation and sector
        # planning on the old industry after the change (A-03).
        # Receipts and skills stay as they are, deliberately. There
        # is no occupation -> income or occupation -> skill table to
        # derive new values from: LIB maps activities (not
        # occupations) to skills, legacy_v4.SPECIAL maps the initial
        # actor ids (not occupations) to special activities, and the
        # prototype people each carry one person's finances, which
        # init_pop.spread then varies per person precisely so that
        # one occupation does not mean one income. Copying a
        # prototype's receipts or skills would invent a mapping the
        # rest of the code does not have. The options for changing
        # this are recorded in
        # docs/decisions/occupation-change-income-skills.md (A-03).
        a['industry'] = sectors.classify(a)
        record_transition(w, k, 'occupation', old, target, cost)
        log(w, 'occupation_change', actor=k, previous=old,
            occupation=target, cost_cents=cost)
        out.append({'actor': k, 'from': old, 'to': target})
    return out


def season_end(w, rng, log, api):
    return occupation_sweep(w, rng, log, api)


def occupation_change_rate(w, adult_years):
    """Measured occupation-change rate per adult-year, from the
    recorded history (the acceptance measurement of plan 1.6 P8)."""
    stats = w.get('lifecourse_stats', {})
    changes = sum(stats.get('occupation_changes', {}).values())
    if not adult_years:
        return 0.0
    return changes / adult_years


# --- E: reputation adapter and inheritance ---------------------------------

def note_reputation(w, observer, target, value):
    """Record one observation of target by observer (sufficient
    statistics: count and running mean)."""
    if not enabled(w):
        return False
    rep = w.setdefault('reputation', {})
    row = rep.setdefault(observer, {}).setdefault(
        target, {'n': 0, 'mean': 0.0, 'inherited_mean': None,
                 'prior_weight': 0.0})
    row['n'] += 1
    row['mean'] += (value - row['mean']) / row['n']
    return True


def reputation_prior(w, observer, target):
    """The observer's current prior mean for target: the inherited
    prior blended with the observer's own evidence, the prior's
    weight washing out as evidence accumulates. None when the
    observer holds nothing about the target."""
    row = w.get('reputation', {}).get(observer, {}).get(target)
    if row is None:
        return None
    if row['n'] == 0:
        return row['inherited_mean']
    if row['inherited_mean'] is None or not row['prior_weight']:
        return row['mean']
    weight = row['prior_weight']
    return (row['inherited_mean'] * weight
            + row['mean'] * row['n']) / (weight + row['n'])


def inherit_reputation(w, child, parents):
    """At majority: observers who hold a reputation of a parent hold
    a prior for the child, weighted by coefficient x the evidence
    behind the parent's reputation. With coefficient 0 nothing is
    created (the present behaviour, unchanged)."""
    if not enabled(w):
        return 0
    coef = params(w)['reputation_inherit_coef']
    if not coef:
        return 0
    rep = w.get('reputation', {})
    created = 0
    for observer in sorted(rep):
        if observer == child:
            continue
        rows = rep[observer]
        sources = [rows[p] for p in parents if p in rows]
        if not sources:
            continue
        total_n = sum(s['n'] for s in sources)
        if not total_n:
            continue
        mean = sum(s['mean'] * s['n'] for s in sources) / total_n
        rows[child] = {'n': 0, 'mean': 0.0, 'inherited_mean': mean,
                       'prior_weight': coef * total_n}
        created += 1
    return created


# --- E: cohorts from shared recall ------------------------------------------

def recall_sharing(w):
    """actor -> Counter(event target -> recall-reference count),
    derived from the world's decision records: a party to a decision
    whose motion carried recall-type refs shares those references.
    """
    import decision_records
    import history_base
    sharing = {}
    for row in decision_records.records(w):
        refs = [ref for ref in history_base.motion_refs(w, row['motion_id'])
                if ref.get('type') == 'recall']
        if not refs:
            continue
        for party in row['parties']:
            counter = sharing.setdefault(party['actor'], Counter())
            for ref in refs:
                counter[ref['target']] += 1
    return sharing


def shared_strength(counter_a, counter_b):
    return sum(min(n, counter_b.get(target, 0))
               for target, n in counter_a.items())


def cohorts(sharing, threshold=None):
    """Connected groups (size >= 2) whose pairwise sharing strength
    reaches the threshold, as sorted lists of actor ids."""
    if threshold is None:
        threshold = DEFAULTS['cohort_share_threshold']
    actors = sorted(sharing)
    parent = {k: k for k in actors}

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for i, a in enumerate(actors):
        for b in actors[i + 1:]:
            if shared_strength(sharing[a], sharing[b]) >= threshold:
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[rb] = ra
    groups = {}
    for k in actors:
        groups.setdefault(find(k), []).append(k)
    return sorted(sorted(members) for members in groups.values()
                  if len(members) >= 2)


def cohort_effect(birth_years, sharing, threshold=None):
    """Mean sharing strength within same-birth-year pairs minus the
    mean across different-birth-year pairs. Positive when shared
    recall clusters by birth year; the birth-year shuffle control
    (relabel the years, keep the sharing) must make it vanish.
    """
    actors = sorted(k for k in sharing if k in birth_years)
    within, across = [], []
    for i, a in enumerate(actors):
        for b in actors[i + 1:]:
            strength = shared_strength(sharing[a], sharing[b])
            if birth_years[a] == birth_years[b]:
                within.append(strength)
            else:
                across.append(strength)
    if not within or not across:
        return 0.0
    return (sum(within) / len(within)) - (sum(across) / len(across))


def birth_years(w):
    """actor -> birth year, derived from the current period and age
    (analysis-side derivation; the world stores no birth year)."""
    return {k: (w['period'] + 1) - a.get('age', 0)
            for k, a in w['actors'].items()}
