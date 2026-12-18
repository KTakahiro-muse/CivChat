"""Shared record substrate for the history package (P1).

Domain- and lineage-generic vessels only: a version flag, the generalized
typed reference form, and the motion-ID scheme for governance records.
Beliefs, precedents and traits themselves live in their lineage modules;
this module carries no domain knowledge and never imports engine (world
dicts are passed in). Recording under this substrate is write-only:
simulation code does not read the record layer, recording consumes no RNG
and emits no events, so a world with recording on produces the identical
event stream and -- record keys aside -- the identical world state.

Generalized refs (design section 2.1): ref = {target_kind, target, type,
lineage, weight?, path?}. Types follow the lineage table: evidence
(epistemic), precedent (normative), recall / lineage (affective), cause
(cross-cutting; the general form of the caused_by refs stage 0 used).
Stage 0 (learning.py) already writes refs in its own minimal form
{'id', 'kind'} with kinds evidence / caused_by / precedent / belief;
from_learning_ref converts those without touching learning.py. The
'belief' kind is retained as an epistemic-internal type whose target is a
hypothesis id; unifying it is left to the stage that next touches the
learning refs (P2a / P5), and is recorded as a known seam.
"""

VERSION = 1

REF_TYPES = ('evidence', 'precedent', 'recall', 'lineage', 'cause', 'belief')
TARGET_KINDS = ('event', 'motion', 'hypothesis', 'history', 'obligation')
LINEAGES = {'evidence': 'epistemic', 'belief': 'epistemic',
            'precedent': 'normative',
            'recall': 'affective', 'lineage': 'affective',
            'cause': None}

# World-state keys owned by the record layer. Digest comparisons of the
# world exclude exactly these keys (the established record-layer practice,
# cf. decision_traces in U11); the event stream is never excluded.
RECORD_KEYS = ('history_record_version', 'decision_records', 'motion_refs',
               'emotion_traits', 'institution_archives', 'extinction_log',
               'world_records_version', 'world_dictionaries',
               'world_obligation_views', 'world_record_modes')


# --- flag -----------------------------------------------------------------

def enabled(w):
    return w.get('history_record_version', 0) >= VERSION


def configure(w, on=True):
    if type(on) is not bool:
        raise ValueError('history recording flag must be a bool')
    if on:
        w['history_record_version'] = VERSION
    else:
        w.pop('history_record_version', None)


# --- generalized typed refs -------------------------------------------------

def make_ref(target_kind, target, ref_type, weight=None, path=None):
    if target_kind not in TARGET_KINDS:
        raise ValueError(f'unknown ref target kind: {target_kind!r}')
    if ref_type not in REF_TYPES:
        raise ValueError(f'unknown ref type: {ref_type!r}')
    ref = {'target_kind': target_kind, 'target': target, 'type': ref_type,
           'lineage': LINEAGES[ref_type]}
    if weight is not None:
        ref['weight'] = weight
    if path is not None:
        ref['path'] = path
    return ref


def event_ref(event_id, ref_type, weight=None, path=None):
    return make_ref('event', event_id, ref_type, weight, path)


def motion_ref(mid, ref_type='precedent', weight=None, path=None):
    return make_ref('motion', mid, ref_type, weight, path)


def obligation_ref(cid, ref_type, weight=None, path=None):
    return make_ref('obligation', cid, ref_type, weight, path)


def history_ref(institution_id, period, ref_type='evidence', weight=None,
                path=None):
    return make_ref('history', f'{institution_id}:{period}', ref_type,
                    weight, path)


_LEARNING_KIND_MAP = {'evidence': 'evidence', 'caused_by': 'cause',
                      'precedent': 'precedent', 'belief': 'belief'}


def from_learning_ref(ref):
    """Convert a stage-0 learning ref {'id', 'kind'} to the general form."""
    kind = ref['kind']
    if kind not in _LEARNING_KIND_MAP:
        raise ValueError(f'unknown learning ref kind: {kind!r}')
    target_kind = 'hypothesis' if kind == 'belief' else 'event'
    return make_ref(target_kind, ref['id'], _LEARNING_KIND_MAP[kind],
                    path='own')


# --- motion IDs (A-1: sequential ids for governance motions) ----------------
#
# Motions are append-only rows in g['motions']; a motion's id is derived
# from its institution and its 1-based position, so ids need no state of
# their own and stay stable across checkpoints. Recording the id (and the
# refs) lives in the record layer, not on the motion row, so the world
# state outside RECORD_KEYS is untouched.

def motion_id(institution_id, index):
    return f'{institution_id}:M{index + 1}'


def find_motion(w, mid):
    """Resolve a motion id to (institution_id, index, row) or None."""
    for rid, g in w.get('institutions', {}).items():
        prefix = f'{rid}:M'
        if not mid.startswith(prefix):
            continue
        rest = mid[len(prefix):]
        if not rest.isdecimal():
            continue
        index = int(rest) - 1
        motions = g.get('motions', [])
        if 0 <= index < len(motions):
            return rid, index, motions[index]
    return None


def record_motion_refs(w, mid, refs):
    for ref in refs:
        validate_ref_shape(ref)
    store = w.setdefault('motion_refs', {})
    store[mid] = list(refs)
    return store[mid]


def motion_refs(w, mid):
    return list(w.get('motion_refs', {}).get(mid, []))


# --- ref soundness ------------------------------------------------------------

def validate_ref_shape(ref):
    if not isinstance(ref, dict):
        raise ValueError('ref must be an object')
    extra = set(ref) - {'target_kind', 'target', 'type', 'lineage',
                        'weight', 'path'}
    if extra:
        raise ValueError(f'unknown ref keys: {sorted(extra)}')
    if ref.get('target_kind') not in TARGET_KINDS:
        raise ValueError(f"unknown ref target kind: {ref.get('target_kind')!r}")
    if ref.get('type') not in REF_TYPES:
        raise ValueError(f"unknown ref type: {ref.get('type')!r}")
    if ref.get('lineage') != LINEAGES[ref['type']]:
        raise ValueError('ref lineage does not match its type')
    if 'weight' in ref and not isinstance(ref['weight'], (int, float)):
        raise ValueError('ref weight must be a number')
    if 'path' in ref and not isinstance(ref['path'], str):
        raise ValueError('ref path must be a string')
    return ref


def ref_errors(w, ref, period):
    """Soundness of one ref against the world at `period`.

    A ref is sound when its target exists and is not dated after `period`
    (no future refs, no dangling refs). Events that have rotated out of
    the in-memory window are checked against event_seq only; their period
    is then taken from the journal by readers that need it.
    """
    validate_ref_shape(ref)
    kind, target = ref['target_kind'], ref['target']
    if kind == 'event':
        if not isinstance(target, int) or target < 1:
            return ['event ref target must be a positive event id']
        if target > w.get('event_seq', 0):
            return ['event ref points past the recorded event stream']
        for event in w.get('events', []):
            if event.get('id') == target:
                if event.get('period', 0) > period:
                    return ['event ref points to a later period']
                break
        return []
    if kind == 'motion':
        found = find_motion(w, target)
        if found is None:
            return ['motion ref target does not exist']
        if found[2].get('period', 0) > period:
            return ['motion ref points to a later period']
        return []
    if kind == 'hypothesis':
        for store in w.get('beliefs', {}).values():
            hyp = store.get('hypotheses', {}).get(target)
            if hyp is not None:
                if hyp.get('created_season', 0) > period:
                    return ['hypothesis ref points to a later period']
                return []
        return ['hypothesis ref target does not exist']
    if kind == 'obligation':
        if not isinstance(target, str) or not target:
            return ['obligation ref target must be a contract id string']
        recorded = w.get('econ_obligations', {}).get(target)
        if recorded is not None:
            if recorded.get('period', 0) > period:
                return ['obligation ref points to a later period']
            return []
        if target in w.get('contracts', {}):
            return []
        return ['obligation ref target does not exist']
    # history: target is '<institution_id>:<period>'
    rid, sep, when = target.rpartition(':')
    if not sep or not when.isdecimal():
        return ['history ref target must be institution:period']
    g = w.get('institutions', {}).get(rid)
    if g is None:
        return ['history ref institution does not exist']
    if int(when) > period:
        return ['history ref points to a later period']
    if not any(row.get('period') == int(when) for row in g.get('history', [])):
        return ['history ref period has no history entry']
    return []


def check_refs(w, refs, period):
    """All soundness errors for a ref list (empty list means 100% sound)."""
    errors = []
    for ref in refs:
        errors.extend(ref_errors(w, ref, period))
    return errors


def all_recorded_refs(w):
    """Every ref held in the record layer (motion refs, for audits)."""
    out = []
    for mid in sorted(w.get('motion_refs', {})):
        out.extend(w['motion_refs'][mid])
    return out
