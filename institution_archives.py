"""Institution archives, recorded (P1b).

Design section 2.1-3 (the retention vessel) and 3.6: an institution's
archive is the finite vessel from which precedent may later be read
(P3 restricts precedent reading to archives). This stage only records
the archive; nothing reads it back, and no capacity is imposed yet --
capacity and loss arrive with P4.

The archive of an institution is derived from its append-only state:
g['history'] (the per-period rows institutions.run appends) and
g['motions'] (the append-only motion rows of governance). Each motion
is stored with its A-1 motion id (history_base.motion_id), so later
stages refer to motions by id rather than by position. The record is
rebuilt by a per-period sweep (extinction.sweep is the driver), which
keeps it idempotent: rebuilding from append-only state can only extend
or reproduce what is already recorded, never rewrite it.

Recording is write-only, consumes no RNG and emits no events.
"""

from copy import deepcopy

import history_base

VERSION = 1
RECORD_KEY = 'institution_archives'


def build_archive(institution_id, g):
    """The archive record for one institution, from its live state."""
    motions = []
    for index, row in enumerate(g.get('motions', [])):
        entry = deepcopy(row)
        entry['motion_id'] = history_base.motion_id(institution_id, index)
        motions.append(entry)
    return {'version': VERSION, 'institution': institution_id,
            'history': deepcopy(g.get('history', [])),
            'motions': motions}


def build_all(w):
    return {rid: build_archive(rid, g)
            for rid, g in sorted(w.get('institutions', {}).items())}


def record(w):
    """Refresh the recorded archives from the institutions' state.

    Idempotent per period: the record is a pure function of the
    append-only state, so re-recording the same state changes nothing.
    Returns the store, or None when recording is off.
    """
    if not history_base.enabled(w):
        return None
    w[RECORD_KEY] = build_all(w)
    return w[RECORD_KEY]


def archives(w):
    return deepcopy(w.get(RECORD_KEY, {}))


def for_institution(w, institution_id):
    entry = w.get(RECORD_KEY, {}).get(institution_id)
    return deepcopy(entry) if entry is not None else None


def counts(entry):
    """(history rows, motion rows) held by one archive record."""
    return len(entry.get('history', [])), len(entry.get('motions', []))
