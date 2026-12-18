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
    return (isinstance(content, dict)
            and type(content.get('hypothesis')) is str
            and len(content['hypothesis']) > 0)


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
