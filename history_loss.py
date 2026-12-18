"""Actual loss for extinct bearers (P4: D, loss and discontinuity).

Design section 3 (D) and plan section 1.6 (P4): P1b's extinction
sweep enumerates what a disappearing bearer was holding and records
the counts, changing nothing. This module attaches the loss policy
to those enumerations:

- belief.lost: when a person dies, the hypotheses in their belief
  store are lost -- removed from the store. The loss is written to
  the loss log with the lost hypothesis ids and their forms, so the
  loss itself leaves a trace: a reference to a lost hypothesis
  resolves as lost, never as silently absent, and no past record is
  rewritten (the loss is a loss of records, not a rewrite of past
  causality -- plan section 1.6, P4 acceptance).
- Archive loss: when an institution is dissolved, its archive is
  lost. The recorded archive becomes a trace stub (holder, loss
  period, the counts it held at loss) with no history or motion
  rows, and the per-period archive rebuild respects the loss
  (institution_archives.record consults the loss log), so the past
  the institution held can no longer be read back -- precedent
  reading (P3) included. An institution that merged is a transfer,
  not a loss, and is left alone.

Flag: ``history_loss_version >= 1`` in the world dict, on top of
the history record layer (history_base). With the flag off, apply()
is never called by the driver and changes nothing, so every
flag-off digest is unchanged. This step consumes no RNG: the loss
here is deterministic. The trace-dependent reactivation of a later
P4 step involves probability and gets its own RNG domain, declared
when it lands (plan section 3.7, 3-C).

Drive point (3-B declaration, plan section 4 "P4 start
declaration"): run.advance, directly after extinction.sweep at the
existing sweep point (after play.advance, before play.commit).
apply() works from the extinction_log entries it has not processed
yet; the processed set is derived from the loss log itself, so
resuming a run cannot apply a loss twice.
"""

import history_base
import institution_archives

VERSION = 1
LOG_KEY = 'history_loss_log'


def enabled(w):
    return w.get('history_loss_version', 0) >= VERSION


def configure(w, on):
    if on:
        w['history_loss_version'] = VERSION
    else:
        w.pop('history_loss_version', None)


def lost_archive_ids(w):
    """Institutions whose archive has been lost (from the loss log)."""
    return {entry['holder'] for entry in w.get(LOG_KEY, [])
            if entry.get('kind') == 'archive_lost'}


def _processed(w):
    return {(entry['holder_kind'], entry['holder'])
            for entry in w.get(LOG_KEY, [])}


def _lose_beliefs(w, entry, log):
    holder = entry['holder']
    store = w.get('beliefs', {}).get(holder, {})
    hypotheses = store.get('hypotheses', {})
    lost = [{'id': hyp_id,
             'form': hyp.get('form'),
             'status': hyp.get('status')}
            for hyp_id, hyp in sorted(hypotheses.items())]
    if hypotheses:
        store['hypotheses'] = {}
    record = {'version': VERSION, 'period': w['period'],
              'kind': 'belief_lost', 'holder_kind': 'person',
              'holder': holder, 'count': len(lost),
              'hypotheses': lost}
    log.append(record)
    return record


def _lose_archive(w, entry, log):
    holder = entry['holder']
    record = {'version': VERSION, 'period': w['period'],
              'kind': 'archive_lost', 'holder_kind': 'institution',
              'holder': holder,
              'archive_history': entry.get('archive_history', 0),
              'archive_motions': entry.get('archive_motions', 0)}
    log.append(record)
    archives = w.get(institution_archives.RECORD_KEY, {})
    if holder in archives:
        archives[holder] = institution_archives.lost_stub(
            holder, record)
    return record


def apply(w):
    """Apply the loss policy to unprocessed extinction entries.

    Returns the loss records appended by this call ([] when the
    flag is off, the record layer is off, or nothing is new).
    Transfer candidates (merged institutions) are not losses and
    are skipped without a record.
    """
    if not enabled(w) or not history_base.enabled(w):
        return []
    log = w.setdefault(LOG_KEY, [])
    done = _processed(w)
    appended = []
    for entry in w.get('extinction_log', []):
        key = (entry.get('holder_kind'), entry.get('holder'))
        if key in done:
            continue
        if entry.get('holder_kind') == 'person':
            appended.append(_lose_beliefs(w, entry, log))
            done.add(key)
        elif (entry.get('holder_kind') == 'institution'
              and entry.get('kind') == 'loss_candidate'):
            appended.append(_lose_archive(w, entry, log))
            done.add(key)
    return appended
