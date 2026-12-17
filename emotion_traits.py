"""Emotion traits, stage 0: the M1 / M2 matrices as data (P1b).

Design section 5.1: the affect lineage carries two matrices.
M1 (the A-trait, condition layer) maps context classes to the emotions
they give rise to; M2 (the E-trait, elicitation layer) maps emotions to
the decision domains they tilt. Stage 0 only *writes these matrices
down as data*, with the defaults equal to the current constants, so the
record can later be read, inherited and varied (P9) without stage 0
itself changing any behaviour. Nothing here is read by simulation code:
emotions.py and affect_dynamics.py keep their own constants, and this
module derives its tables from them (never the reverse). Recording is
write-only, consumes no RNG and emits no events.

Seams and limits (recorded here, in the manner of history_base):

* M1 row support is conditional. emotions.palette() decides a
  context's palette from event fields as well as the kind (exchange
  reads 'accepted', activity reads 'attempts' / 'successes' /
  'activity', mining kinds read 'status', and a generic chain keys off
  'success' and kind prefixes / suffixes). The per-context rows below
  therefore carry the explicit PALETTES support where one exists and
  otherwise point at 'palette_rules': the same fallback chain, encoded
  as ordered data (match descriptors + palette specs) and interpreted
  by resolve_palette(). The interpreter's match semantics (field
  presence, truthiness, prefix / suffix tests, first match wins) are
  the part that stays code; every constant in the chain is data.
* The bereaved role is not a row: in observe() a bereaved participant
  draws with base rate 1.0 regardless of context. That override is
  recorded under 'observe', not folded into the rows.
* M2 is recorded in its current decomposed form (design 5.1): an
  emotion x 7-dimension vector table (affect_dynamics.VECTORS over
  DIMS) times dimension -> domain coefficient tables transcribed from
  the bias functions of affect_dynamics (activity / goal / acceptance
  / performance / relationship). The bias coefficients live in code,
  not in module constants, so they are transcribed here and pinned by
  equivalence tests against the live functions.
* The dimension -> domain side is not closed by these tables alone:
  affect_dynamics.decision_snapshot() adds attribution.bias (a
  per-holder, per-target association vector, capped at +/-0.3 per
  dimension) on top of snapshot(). That addition is state, not a
  constant, so it is recorded as a named seam ('attribution_addend'),
  not as data.
* ingest() is recorded with its base-path constants (gain coefficient
  0.60 x intensity, decay 0.48, vector cap 1.0). Its conditional
  branches are seams, not data: a concept_id row is re-vectored by
  affective_culture, attribution.ingest runs alongside, and under
  social_dynamics_version / adaptive_version the gain and decay are
  modulated per row. Those branches read other version flags and
  per-row state; encoding them is left to the stage that first varies
  the traits.
* Individual rows (a bearer's own tendencies) are *not* materialized
  for all bearers (load). individual_traits() derives one bearer's row
  on demand by calling the existing pure derivations in emotions
  (_base_traits / _disposition); it allocates nothing in the world.
"""

from copy import deepcopy

import affect_dynamics as dynamics
import emotions
import history_base

VERSION = 1
RECORD_KEY = 'emotion_traits'

# --- M1: condition matrix ---------------------------------------------------
#
# Palette specs are data: {'labels': [...]} for an explicit support, or
# {'sets': [name, ...]} for the union of the named sets below. Match
# descriptors for the fallback chain: the first rule whose 'match'
# holds wins. A match is a dict of tests; all tests must hold.
#   kind_in        event kind is one of the listed kinds
#   kind_eq        event kind equals the value
#   kind_prefix    event kind starts with the value
#   kind_suffix    event kind ends with the value
#   field_present  the field is present in the event
#   field_truthy   the field is present and truthy
#   field_falsy    the field is absent or falsy
#   field_eq       the field equals the value
#   field_in       the field is one of the listed values
#   attempts_nonzero_and_successes_zero
#                  palette()'s activity failure test, kept as one named
#                  composite test because it conjoins two fields

_NAMED_SET_NAMES = ('POS', 'NEG', 'MIX', 'GOOD', 'BAD', 'NEUTRAL',
                    'SOCIAL')


def _named_sets():
    return {name: list(getattr(emotions, name))
            for name in _NAMED_SET_NAMES}


def _sets(*names):
    return {'sets': list(names)}


def _labels(labels):
    return {'labels': list(labels)}


# The palette() fallback chain, in palette()'s own order. The explicit
# PALETTES lookup precedes it (rule 'explicit_palette').
PALETTE_RULES = [
    {'name': 'exchange_accepted',
     'match': {'kind_eq': 'exchange', 'field_truthy': 'accepted'},
     'palette': _sets('SOCIAL')},
    {'name': 'exchange_not_accepted',
     'match': {'kind_eq': 'exchange', 'field_falsy': 'accepted'},
     'palette': _labels(('悔しさ', '恥', '孤独', '戸惑い', '怒り',
                         '無関心'))},
    {'name': 'activity_all_failed',
     'match': {'kind_eq': 'activity',
               'attempts_nonzero_and_successes_zero': True},
     'palette': _sets('BAD')},
    {'name': 'activity_rest_leisure',
     'match': {'kind_eq': 'activity',
               'field_in': ('activity', ('rest', 'leisure'))},
     'palette': _sets('NEUTRAL')},
    {'name': 'activity_default',
     'match': {'kind_eq': 'activity'},
     'palette': _sets('GOOD', 'NEUTRAL')},
    {'name': 'success_field',
     'match': {'field_present': 'success', 'field_truthy': 'success'},
     'palette': _sets('GOOD')},
    {'name': 'success_field_failed',
     'match': {'field_present': 'success', 'field_falsy': 'success'},
     'palette': _sets('BAD')},
    {'name': 'mining_observed',
     'match': {'kind_prefix': 'mining', 'field_present': 'status',
               'field_eq': ('status', 'observed')},
     'palette': {'sets': ['GOOD'], 'extra_labels': ['好奇心', '困惑']}},
    {'name': 'mining_not_observed',
     'match': {'kind_prefix': 'mining', 'field_present': 'status'},
     'palette': _sets('BAD')},
    {'name': 'failure_suffix',
     'match': {'kind_suffix': 'failure'},
     'palette': _sets('BAD')},
    {'name': 'success_suffix_or_invention',
     'match': {'kind_suffix': 'success'},
     'palette': _sets('GOOD')},
    {'name': 'invention',
     'match': {'kind_eq': 'invention'},
     'palette': _sets('GOOD')},
    {'name': 'social_prefixes',
     'match': {'kind_prefix': ('life_', 'culture_', 'institution_')},
     'palette': _sets('SOCIAL', 'NEUTRAL')},
    {'name': 'default',
     'match': {},
     'palette': _sets('NEUTRAL')},
]


def _match_holds(match, event):
    kind = event.get('kind')
    for test, value in match.items():
        if test == 'kind_in':
            if kind not in value:
                return False
        elif test == 'kind_eq':
            if kind != value:
                return False
        elif test == 'kind_prefix':
            prefixes = (value,) if isinstance(value, str) else value
            if not any(kind.startswith(p) for p in prefixes):
                return False
        elif test == 'kind_suffix':
            if not kind.endswith(value):
                return False
        elif test == 'field_present':
            if value not in event:
                return False
        elif test == 'field_truthy':
            if not event.get(value):
                return False
        elif test == 'field_falsy':
            if event.get(value):
                return False
        elif test == 'field_eq':
            field, expected = value
            if event.get(field) != expected:
                return False
        elif test == 'field_in':
            field, options = value
            if event.get(field) not in options:
                return False
        elif test == 'attempts_nonzero_and_successes_zero':
            if not (event.get('attempts')
                    and event.get('successes') == 0):
                return False
        else:  # pragma: no cover - the table above is closed
            raise ValueError(f'unknown palette match test: {test!r}')
    return True


def _spec_labels(spec, named):
    labels = []
    for name in spec.get('sets', []):
        labels.extend(named[name])
    labels.extend(spec.get('labels', []))
    labels.extend(spec.get('extra_labels', []))
    return tuple(labels)


def resolve_palette(event, m1=None):
    """Reproduce emotions.palette(event) from the recorded M1 data."""
    if m1 is None:
        m1 = materialize_m1()
    named = m1['named_sets']
    kind = event['kind']
    if kind in m1['explicit_palettes']:
        return tuple(m1['explicit_palettes'][kind])
    for rule in m1['palette_rules']:
        if _match_holds(rule['match'], event):
            return _spec_labels(rule['palette'], named)
    raise AssertionError('palette rules must end in a default rule')


def materialize_m1():
    """The condition matrix, derived from the live emotions constants."""
    named = _named_sets()
    contexts = {}
    for kind in sorted(set(emotions.RATES) | set(emotions.PALETTES)):
        row = {'base_rate': emotions.RATES.get(kind)}
        if kind in emotions.PALETTES:
            row['support'] = list(emotions.PALETTES[kind])
            row['support_source'] = 'PALETTES'
        else:
            row['support'] = None
            row['support_source'] = 'palette_rules'
        contexts[kind] = row
    return {
        'version': VERSION,
        'vocabulary': list(emotions.ALL),
        'named_sets': named,
        'groups': {name: list(labels)
                   for name, labels in emotions.GROUPS.items()},
        'contexts': contexts,
        'explicit_palettes': {kind: list(labels) for kind, labels
                              in emotions.PALETTES.items()},
        'palette_rules': deepcopy(PALETTE_RULES),
        'observe': {
            # observe(): a draw below .025 leaves the contextual
            # palette; below .05 (cumulative) it picks among the
            # bearer's lowest-propensity fifth of the vocabulary.
            'context_outlier_below': 0.025,
            'disposition_outlier_below': 0.05,
            'disposition_outlier_pool': 'lowest fifth of ALL by '
                                        'tendency (at least 1)',
            'bereaved_base_rate': 1.0,
            'intensity': 'betavariate(2, 3), rounded to 2 places',
        },
        'trait_generation': {
            # _base_traits: .20 + .80 * rand per label; _disposition
            # then scales group labels by .75 + .5 * preference.
            'base_low': 0.20, 'base_span': 0.80,
            'group_multiplier_low': 0.75, 'group_multiplier_span': 0.5,
            'default_preference': 0.5,
        },
    }


# --- M2: elicitation matrix (decomposed form) -------------------------------
#
# Dimension -> domain coefficient tables, transcribed from the bias
# functions of affect_dynamics and pinned by equivalence tests there.
# Each entry: coefficients over DIMS plus the cap applied by limit().

_ACTIVITY_DOMAIN = [
    {'activities': ['social', 'family', 'care', 'aid', 'civic',
                    'negotiation'],
     'coeffs': {'social': .12, 'drive': .035, 'caution': -.05,
                'friction': -.035}, 'cap': .18},
    {'activities': ['research', 'learn', 'create', 'publication',
                    'training'],
     'coeffs': {'explore': .10, 'drive': .075, 'focus': .025,
                'rest': -.035}, 'cap': .18},
    {'activities': ['travel', 'trade', 'investment'],
     'coeffs': {'explore': .08, 'drive': .05, 'caution': -.09},
     'cap': .18},
    {'activities': ['rest'],
     'coeffs': {'rest': .15, 'drive': -.06}, 'cap': .18},
    {'activities': None,  # the function's else branch
     'coeffs': {'drive': .075, 'focus': .025, 'rest': -.045},
     'cap': .18},
]

_GOAL_DOMAIN = {
    'security': {'coeffs': {'caution': .12, 'drive': .045}, 'cap': .18},
    'belonging': {'coeffs': {'social': .14, 'friction': -.035},
                  'cap': .18},
    'curiosity': {'coeffs': {'explore': .13, 'drive': .035}, 'cap': .18},
    'expression': {'coeffs': {'explore': .075, 'drive': .085},
                   'cap': .18},
    'rest': {'coeffs': {'rest': .14, 'drive': -.05}, 'cap': .18},
    'default': {'coeffs': {}, 'cap': .18},
}


def materialize_m2():
    """The elicitation matrix in decomposed form, from affect_dynamics."""
    return {
        'version': VERSION,
        'form': 'decomposed: (emotion x dims) x (dims -> domain)',
        'dims': list(dynamics.DIMS),
        'dims_note': 'outward engagement, activation, exploration, '
                     'concentration, caution, withdrawal/rest, '
                     'interpersonal friction (engineering assumptions, '
                     'affect_dynamics header)',
        'vectors': {label: list(dynamics.VECTORS[label])
                    for label in dynamics.VECTORS},
        'domains': {
            'activity': deepcopy(_ACTIVITY_DOMAIN),
            'goal': deepcopy(_GOAL_DOMAIN),
            'acceptance': {'coeffs': {'social': .13, 'caution': -.085,
                                      'friction': -.09}, 'cap': .18},
            'performance': {'coeffs': {'focus': .055, 'drive': .025,
                                       'rest': -.018}, 'cap': .08},
            'relationship': {
                'note': 'directed reaction during an encounter; the '
                        'other party\'s vector tilts the tie, it does '
                        'not pass through the holder\'s own state',
                'accepted_factor': 1.0, 'rejected_factor': 0.35,
                'fields': {
                    'affinity': {'social': .024, 'friction': -.021},
                    'conflict': {'friction': .025, 'social': -.014},
                },
                'min_change': 0.0001,
            },
        },
        'ingest': {
            'gain': '0.60 * intensity', 'gain_coefficient': 0.60,
            'decay': 0.48, 'vector_cap': 1.0, 'recent_max': 8,
            'consume_retention': 0.91,
            'consume_floor': 0.005,
            'seams': [
                'concept_id rows are re-vectored by '
                'affective_culture.vector',
                'attribution.ingest runs alongside ingest when '
                'attribution_version is set',
                'social_dynamics_version modulates gain and decay '
                'per row (alignment-based, with an RNG draw)',
                'adaptive_version further scales gain via '
                'dynamics.response',
                'snapshot() adds the bereavement vector while '
                'mourning lasts',
            ],
        },
        'attribution_addend': {
            'note': 'decision_snapshot()/decision_snapshots() add '
                    'attribution.bias (per-holder association vectors '
                    'over DIMS, each dimension capped at +/-0.3, '
                    'decayed by 0.94 per period) to snapshot(); this '
                    'is holder state, not a trait constant',
            'per_dimension_cap': 0.3, 'decay': 0.94,
            'ingest_vector_weight': 0.18,
        },
    }


def materialize():
    return {'version': VERSION, 'm1': materialize_m1(),
            'm2': materialize_m2()}


# --- individual rows (derived on demand, never bulk-materialized) -----------

def individual_traits(seed, actor_id, rng, preferences=None):
    """One bearer's tendency row, via emotions' own pure derivations.

    rng is the engine-style callable emotions expects (api.rng). With
    preferences (a mapping like an actor's 'preferences'), the group
    multipliers of _disposition apply; without, the base row is
    returned. Pure: allocates nothing in any world.
    """
    if preferences is None:
        return dict(emotions._base_traits(seed, actor_id, rng))
    weights = tuple(preferences.get(pref, .5) for pref in emotions.GROUPS)
    return dict(emotions._disposition(seed, actor_id, rng, weights))


# --- recording ---------------------------------------------------------------

def record(w):
    """Write the default matrices once, if recording is enabled.

    Idempotent: a world that already carries the record is untouched.
    Returns the stored record, or None when recording is off.
    """
    if not history_base.enabled(w):
        return None
    if RECORD_KEY not in w:
        w[RECORD_KEY] = materialize()
    return w[RECORD_KEY]


def recorded(w):
    return deepcopy(w[RECORD_KEY]) if RECORD_KEY in w else None
