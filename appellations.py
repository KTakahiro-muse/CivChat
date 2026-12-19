"""Formation snapshots and appellations for methods and institutions."""
from copy import deepcopy

import econ_records


def _identity(kind, key):
    if kind not in ('method', 'institution'):
        raise ValueError('unknown entity kind')
    return kind + ':' + key


def record_formation(w, kind, key, core):
    ident = _identity(kind, key)
    history = w.setdefault('entity_history', {})
    if ident not in history:
        history[ident] = dict(core=deepcopy(core), names=[])
        if kind == 'institution' and econ_records.enabled(w):
            # Founding classifies the new institution under a kind:
            # an institution-side classification act (design 6.6),
            # recorded in the econ record layer when it is on.
            econ_records.record_classification_act(
                w, 'institution', key, 'kind', core['kind'],
                core['founder'], 'institution', [], core['formed'])


def assign_name(w, kind, key, name, by=None, origin='interpret', scope=None, evidence=None):
    ident = _identity(kind, key)
    if not isinstance(name, str) or not name.strip():
        raise ValueError('name required')
    if key not in w.get(kind + 's', {}):
        raise ValueError('unknown entity')
    period = w['period']
    entry = dict(name=name, by=by, origin=origin, scope=scope,
                 evidence=list(evidence) if evidence else [], named_at=period,
                 effective_from=period, superseded_at=None)
    history = w.setdefault('entity_history', {})
    names = history.setdefault(ident, dict(core=None, names=[]))['names']
    for previous in names:
        if previous['superseded_at'] is None:
            previous['superseded_at'] = period
    names.append(entry)
    if econ_records.enabled(w):econ_records.record_naming(w,kind,key,entry)
    return entry


def current_name(w, kind, key):
    for entry in reversed(name_history(w, kind, key)):
        if entry['superseded_at'] is None:
            return entry['name']
    return None


def name_history(w, kind, key):
    record = w.get('entity_history', {}).get(_identity(kind, key), {})
    return list(record.get('names', []))


def core_attributes(w, kind, key):
    record = w.get('entity_history', {}).get(_identity(kind, key), {})
    return record.get('core')
