"""Bearer-extinction hook, empty execution (P1b).

Design sections 2.1-6 and 3.5 (D): when a bearer -- a person or an
institution -- disappears, each lineage is asked to enumerate what it
was holding, so that transfer, loss and residualization policies can
later be attached per lineage. This stage is the *empty* execution:
the sweep enumerates the holdings and records the counts, and changes
nothing. Holdings themselves are never modified, no event is emitted
and no RNG is consumed; the counts are the baseline that P4 (actual
loss) will be checked against.

Enumeration definitions:

* Person (death: actor of type 'person' with alive == False).
  - Beliefs: the bearer's belief store (w['beliefs']). belief.lost
    candidates are held hypotheses that have been transmitted to no
    one and reported to no institution. The current hypothesis rows
    (learning.py) carry no transmission or report marker: their fields
    are form / status / evidence_refs / origin / season stamps, and
    'origin' is the *adapter's* origin (e.g. 'own_review'), not a
    transmission record; teaching statistics are aggregate Beta
    counts, not per-hypothesis marks. At this stage, therefore, *all*
    hypotheses in a dead bearer's store are counted as lost
    candidates, with the by-status breakdown recorded alongside so P4
    can refine the definition when a marker exists.
  - Affect: the bearer's emotion_records row count, and whether an
    affect_state entry is present.
* Institution (status 'dissolved' or 'merged', set by governance
  close()): the archive contents (history rows, motion rows), taken
  from the recorded archive when present and derived from the
  institution's append-only state otherwise -- the two are the same
  derivation (institution_archives.build_archive). Dissolution is
  counted as a loss candidate; a merger is counted separately as a
  transfer candidate, with 'merged_into' naming the recipient when
  governance recorded it.

Recording: one entry per bearer in the record layer's
'extinction_log', appended by sweep(). A bearer already present in
the log is never re-entered; the set of recorded bearers is derived
from the log itself, so resuming a run cannot duplicate entries.

Driver and its limit: sweep() is driven from run.advance only (after
play.advance, before play.commit), in the manner of gate_log's
recording points in run.advance. Runs driven through other paths
(play directly, gate_session, batch flows) do not sweep, so a bearer
who disappears on such a path is enumerated only when a later
run.advance sweep sees the closed / dead state -- enumeration is
state-based, not event-based, so nothing is missed, but the recorded
period is the sweep's period, not the period of death or closure.
"""

import history_base
import institution_archives

VERSION = 1
RECORD_KEY = 'extinction_log'


# --- pure enumeration ---------------------------------------------------------

def enumerate_person(w, actor_id):
    """What one dead bearer was holding (pure; changes nothing)."""
    store = w.get('beliefs', {}).get(actor_id, {})
    hypotheses = store.get('hypotheses', {})
    by_status = {}
    for hyp in hypotheses.values():
        by_status[hyp.get('status')] = by_status.get(hyp.get('status'),
                                                     0) + 1
    return {
        'holder_kind': 'person', 'holder': actor_id,
        'belief_hypotheses': len(hypotheses),
        # See the module header: no transmission/report marker exists
        # yet, so every held hypothesis is a lost candidate.
        'belief_lost_candidates': len(hypotheses),
        'belief_by_status': by_status,
        'emotion_records': len(w.get('emotion_records', {})
                               .get(actor_id, [])),
        'affect_state': actor_id in w.get('affect_state', {}),
    }


def enumerate_institution(w, institution_id):
    """What one closed institution's archive holds (pure)."""
    g = w.get('institutions', {}).get(institution_id, {})
    entry = institution_archives.for_institution(w, institution_id)
    if entry is None:
        entry = institution_archives.build_archive(institution_id, g)
    history_count, motion_count = institution_archives.counts(entry)
    status = g.get('status', 'active')
    out = {
        'holder_kind': 'institution', 'holder': institution_id,
        'archive_history': history_count,
        'archive_motions': motion_count,
        'closed': g.get('closed'),
        'close_reason': g.get('close_reason'),
    }
    if status == 'merged':
        out['kind'] = 'transfer_candidate'
        out['merged_into'] = g.get('merged_into')
    else:
        out['kind'] = 'loss_candidate'
    return out


def dead_persons(w):
    return sorted(k for k, a in w.get('actors', {}).items()
                  if a.get('type') == 'person'
                  and a.get('alive', True) is False)


def closed_institutions(w):
    return sorted(rid for rid, g in w.get('institutions', {}).items()
                  if g.get('status', 'active') in ('dissolved', 'merged'))


def enumerate_all(w):
    """Every current extinction candidate, persons then institutions."""
    out = [enumerate_person(w, k) for k in dead_persons(w)]
    out.extend(enumerate_institution(w, rid)
               for rid in closed_institutions(w))
    return out


# --- sweep (the empty execution) ----------------------------------------------

def sweep(w):
    """Record one log entry per newly extinct bearer; change nothing else
    in the simulation state.

    Also drives the other P1b recordings that share this drive point
    (the default emotion-trait matrices, once, and the institution
    archives), so a run.advance-driven world records all three.
    Returns the entries appended by this call ([] when recording is
    off or nothing is new).
    """
    if not history_base.enabled(w):
        return []
    import emotion_traits
    emotion_traits.record(w)
    institution_archives.record(w)
    log = w.setdefault(RECORD_KEY, [])
    seen = {(entry['holder_kind'], entry['holder']) for entry in log}
    appended = []
    for entry in enumerate_all(w):
        key = (entry['holder_kind'], entry['holder'])
        if key in seen:
            continue
        seen.add(key)
        entry = {'version': VERSION, 'period': w['period'], **entry}
        log.append(entry)
        appended.append(entry)
    return appended


def entries(w):
    from copy import deepcopy
    return deepcopy(w.get(RECORD_KEY, []))
