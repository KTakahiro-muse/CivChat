"""ADOPT_STANCE: the shared instrument for institutional stances (P6a).

Design: history package sections 3.2 / 4.2 / 4.3 and the (a') five
points (stances design cross-check, 2026-12-17). An institution adopts
or repeals an official stance only through a governance motion -- the
motion field 'stance' handled by governance.propose / governance.vote.
Aggregated statistics never make a stance official on their own
(ledger #39): adoption always passes through a motion.

This unit (P6a) builds the instrument only: the motion field, the
content-type registry, the version chain of adopted stances, and the
read accessor. The first content type, 'hypothesis', is registered
with a minimal content schema (a hypothesis identifier); its full
behaviour (transmission, review triggers in operation, belief-side
scoring) is P6b.

P6b (official_hypothesis.py, plan section 4 declaration of
2026-12-19) adds the content: a hypothesis adoption may carry the
recognition-side content (form, domain_key, evidence_refs) alongside
the identifier; vote_score() below scores stance motions from each
member's own beliefs; and the institution-side store, transmission
and review machinery lives in official_hypothesis.py.

The (a') five points, as shapes in this module:

1. Content types are extensible: CONTENT_TYPES is a registry and
   register_type() adds a type without touching governance.
2. Scope is an attribute of the stance content: every adoption carries
   a scope (default {'kind': 'members'}); the allowed scope kinds are
   declared per content type.
3. Stances are versioned: adoptions and repeals append immutable
   version records to a per-(institution, type) chain; nothing is
   rewritten retroactively. Each version record also stamps the vote
   threshold in force, as the foothold for procedure versions
   (full procedure versioning is N12).
4. The review trigger belongs to the type, not the lineage: each type
   declares its trigger kind, or None for no trigger.
5. The path from a stance to members' learning is not closed: a type
   may declare a learning-effect hook (none does yet), and
   current_stance() is the read accessor a future belief-revision
   read path (design section 6.1) can use. No write-permission table
   is changed by this unit.

Flag off (no stances_version in the world): governance.valid rejects
the 'stance' field, so stance motions cannot exist and none of this
module's code runs during a vote; no RNG is consumed.
"""

VERSION = 1

ACTIONS = ('adopt', 'repeal')
DEFAULT_SCOPE = {'kind': 'members'}


# --- flag -----------------------------------------------------------------

def enabled(w):
    return w.get('stances_version', 0) >= VERSION


def configure(w, on=True):
    if type(on) is not bool:
        raise ValueError('stances flag must be a bool')
    if on:
        w['stances_version'] = VERSION
    else:
        w.pop('stances_version', None)


# --- content-type registry: (a')-1, (a')-4, (a')-5 ------------------------

CONTENT_TYPES = {}


def register_type(type_id, *, scope_kinds=('members',), review_trigger=None,
                  has_evaluation_axis=False, validate=None,
                  learning_effect=None):
    """Register a stance content type.

    review_trigger names the kind of trigger that may open a review
    motion for this type, or None for no trigger (a')-4.
    learning_effect is the reserved hook for an effect path from an
    adopted stance to members' learning parameters (a')-5; no type
    declares one yet, and the slot existing is what keeps the path
    open. validate(content) -> bool checks an adoption's content.
    """
    if type_id in CONTENT_TYPES:
        raise ValueError(f'stance content type already registered: {type_id}')
    CONTENT_TYPES[type_id] = dict(
        scope_kinds=tuple(scope_kinds), review_trigger=review_trigger,
        has_evaluation_axis=bool(has_evaluation_axis), validate=validate,
        learning_effect=learning_effect)


def _validate_hypothesis(content):
    """Hypothesis stance content (P6a minimal form, P6b full form).

    The minimal form is {'hypothesis': identifier}. The full form
    (P6b) adds the recognition-side content -- 'form' (an [a, b]
    numeric pair), 'domain_key' (a string) and 'evidence_refs' (a
    list of event ids) -- which is what the institution store,
    transmission and review machinery reads. Optional fields are
    shape-checked only when present, so a minimal adoption stays
    valid and is recorded as a version without engaging the P6b
    machinery.
    """
    if not isinstance(content, dict):
        return False
    if type(content.get('hypothesis')) is not str \
            or len(content['hypothesis']) == 0:
        return False
    form = content.get('form')
    if form is not None:
        if not isinstance(form, (list, tuple)) or len(form) != 2:
            return False
        if any(isinstance(x, bool) or not isinstance(x, (int, float))
               for x in form):
            return False
    domain = content.get('domain_key')
    if domain is not None and (type(domain) is not str or not domain):
        return False
    refs = content.get('evidence_refs')
    if refs is not None:
        if not isinstance(refs, list) \
                or any(type(x) is not str for x in refs):
            return False
    return True


register_type('hypothesis', review_trigger='prediction_error',
              has_evaluation_axis=True, validate=_validate_hypothesis)


# --- motion values ----------------------------------------------------------

def validate_value(w, g, value):
    """Whether a 'stance' motion value is well-formed in this world.

    Called from governance.valid. Pure: no state change, no RNG.
    """
    if not enabled(w):
        return False
    if not isinstance(value, dict):
        return False
    action = value.get('action')
    if action not in ACTIONS:
        return False
    spec = CONTENT_TYPES.get(value.get('type'))
    if spec is None:
        return False
    scope = value.get('scope', DEFAULT_SCOPE)
    if not isinstance(scope, dict) or scope.get('kind') not in spec['scope_kinds']:
        return False
    if action == 'adopt':
        validate = spec['validate']
        if validate is not None and not validate(value.get('content')):
            return False
    return True


# --- stance state -----------------------------------------------------------

def _chains(g):
    return g.setdefault('stances', {})


def current_stance(w, g, type_id):
    """The currently adopted stance of one type, or None.

    Returns dict(content=..., scope=..., version=..., period=...) of
    the latest adoption not superseded by a repeal. This is the read
    accessor for (a')-5: belief revision (design section 6.1) may be
    extended to read official stances through here.
    """
    chain = _chains(g).get(type_id)
    if not chain:
        return None
    current = None
    for record in chain['versions']:
        if record['action'] == 'adopt':
            current = record
        elif record['action'] == 'repeal':
            current = None
    if current is None:
        return None
    return dict(content=current['content'], scope=current['scope'],
                version=current['version'], period=current['period'])


def apply_stance(w, g, value, vote_threshold):
    """Apply one passed stance motion: append a version record.

    Called from governance._apply_change (immediately, or at the
    season boundary under the T3 flag -- either way the record's
    period is the vote round's period, w['period'] + 1). The version
    chain is append-only; a repeal is a new version, never a rewrite.
    """
    type_id = value['type']
    chains = _chains(g)
    chain = chains.setdefault(type_id, {'versions': []})
    record = dict(
        version=len(chain['versions']) + 1,
        action=value['action'],
        period=w['period'] + 1,
        procedure={'vote_threshold': vote_threshold},
    )
    if value['action'] == 'adopt':
        record['content'] = value.get('content')
        record['scope'] = value.get('scope', DEFAULT_SCOPE)
    chain['versions'].append(record)
    return record


# --- belief-based vote scoring (P6b, ledger #48) ---------------------------

def _belief_score(store, domain_key, form, action):
    """One member's stance-vote score from their own beliefs.

    The member's active hypothesis in the stance's domain decides:
    holding the same form supports adoption and opposes repeal;
    holding a different form does the reverse. A candidate with the
    same form leans toward adoption. No belief in the domain is
    neutral. Pure: reads the belief store only.
    """
    target = [form[0], form[1]]
    active_id = store['active'].get(domain_key)
    if active_id is not None:
        active = store['hypotheses'][active_id]
        if list(active['form']) == target:
            return 0.85 if action == 'adopt' else 0.3
        return 0.3 if action == 'adopt' else 0.6
    for hyp in store['hypotheses'].values():
        if hyp['domain_key'] == domain_key and hyp['status'] == 'candidate' \
                and list(hyp['form']) == target:
            return 0.65 if action == 'adopt' else 0.45
    return 0.5 if action == 'adopt' else 0.55


def vote_score(w, g, k, a, value):
    """Score member k's vote on a stance motion (governance.vote).

    P6b: for 'hypothesis' motions carrying the full content (form +
    domain_key), the score comes from the member's own beliefs via
    _belief_score. Members without a belief store, minimal-form
    adoptions and other content types keep the P6a neutral score, so
    a world without learning votes exactly as P6a did.
    """
    score = (0.55 if value['action'] == 'adopt' else 0.45) \
        + (a.get('solidarity', 0.5) - 0.5) * 0.2
    if value.get('type') != 'hypothesis':
        return score
    store = w.get('beliefs', {}).get(k)
    if store is None:
        return score
    if value['action'] == 'adopt':
        content = value.get('content') or {}
        form, domain = content.get('form'), content.get('domain_key')
        if not form or not domain:
            return score
        return _belief_score(store, domain, form, 'adopt')
    current = current_stance(w, g, 'hypothesis')
    if current is None:
        return score
    content = current['content'] or {}
    form, domain = content.get('form'), content.get('domain_key')
    if not form or not domain:
        return score
    return _belief_score(store, domain, form, 'repeal')
