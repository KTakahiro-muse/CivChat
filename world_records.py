"""In-world records: dictionary compression, undecodable obligations
(N8: activation of the world-internal side of the record design).

Design (revised next-package design, sections 6.2-6.5): the world
keeps its own archives and dictionaries, separate from the external
audit log.  A holder (an institution) may register description rules
-- a dictionary -- in its archive and record obligations in
compressed form, as references to dictionary entries.  Reading such
an obligation inside the world requires the entry; the external
record (econ_records) is never touched by compression and stays
fully restorable for outside observers.

- Dictionary cost is charged in a neutral unit proportional to
  description length (the number of description units of the entry
  text itself), never in implementation bytes, so a change of the
  external encoding cannot change in-world record costs (6.3).
- An obligation whose dictionary entry is lost is not extinguished
  by the substrate and is not auto-fulfilled or enforced: it freezes
  as a residue (6.4).  What loss means for the obligation itself is
  the institution's recorded choice: under an evidential record the
  obligation stands (only proof inside the world is lost); under a
  constitutive record the obligation is extinguished by the loss,
  expressed as an 'extinguished' row appended to its state list by
  the sweep below.  The substrate fixes neither outcome.
- Dictionary loss arrives either entry by entry (lose_entry /
  lose_dictionary) or with archive loss: when the recorded archive
  of an institution has become a loss stub (P4), apply() drops that
  institution's dictionary.

Flag: ``world_records_version >= 1``, on top of the history record
layer and the econ record layer.  With the flag off, apply() changes
nothing and every API raises, so flag-off digests are unchanged.
This module consumes no RNG.

Drive point (3-B declaration, plan section 4 "N8 start
declaration"): run.advance, at the existing sweep point, directly
after history_loss.apply / reactivate.
"""

from copy import deepcopy

import econ_records
import history_base

VERSION = 1
RECORD_KEYS = ('world_records_version', 'world_dictionaries',
               'world_obligation_views', 'world_record_modes')

MODES = ('evidential', 'constitutive')


# --- flag -----------------------------------------------------------------

def enabled(w):
    return w.get('world_records_version', 0) >= VERSION


def configure(w, on=True):
    if type(on) is not bool:
        raise ValueError('world records flag must be a bool')
    if on:
        w['world_records_version'] = VERSION
    else:
        w.pop('world_records_version', None)


def _require(w):
    if not enabled(w):
        raise ValueError('world records are not enabled in this world')


# --- dictionary -------------------------------------------------------------

def _dictionaries(w):
    return w.setdefault('world_dictionaries', {})


def register_entry(w, holder, description):
    """Register a description rule in a holder's in-world dictionary.

    The entry's cost unit count is the description length itself
    (description units), independent of any external encoding.
    Returns the entry id.
    """
    _require(w)
    if not isinstance(description, str) or not description:
        raise ValueError('a dictionary entry needs a description text')
    store = _dictionaries(w).setdefault(holder, {'seq': 0, 'entries': {}})
    store['seq'] += 1
    entry_id = f"{holder}:D{store['seq']}"
    store['entries'][entry_id] = {'description': description,
                                  'units': len(description)}
    return entry_id


def dictionary_cost(w, holder):
    """Total holding cost of a holder's dictionary, in description
    units: the sum of the unit counts of the entries it currently
    holds -- proportional to description length by construction."""
    store = w.get('world_dictionaries', {}).get(holder)
    if store is None:
        return 0
    return sum(entry['units'] for entry in store['entries'].values())


def lose_entry(w, holder, entry_id):
    _require(w)
    store = w.get('world_dictionaries', {}).get(holder)
    if store is not None:
        store['entries'].pop(entry_id, None)
    _refresh_views(w, holder)


def lose_dictionary(w, holder):
    _require(w)
    store = w.get('world_dictionaries', {}).get(holder)
    if store is not None:
        store['entries'] = {}
    _refresh_views(w, holder)


# --- record mode (evidential / constitutive) --------------------------------

def set_record_mode(w, holder, mode):
    _require(w)
    if mode not in MODES:
        raise ValueError(f'unknown record mode: {mode!r}')
    w.setdefault('world_record_modes', {})[holder] = mode


def record_mode(w, holder):
    return w.get('world_record_modes', {}).get(holder, 'evidential')


# --- obligation views ---------------------------------------------------------

def _obligation(w, obligation_id):
    store = w.get('econ_obligations', {})
    if isinstance(store, dict):
        return store.get(obligation_id)
    for record in store:
        if record['id'] == obligation_id:
            return record
    return None


def compress_obligation(w, obligation_id, holder, entry_id):
    """Record an obligation inside the world in compressed form: the
    view holds only a reference to a dictionary entry of the holder.
    The external obligation record is not modified."""
    _require(w)
    if _obligation(w, obligation_id) is None:
        raise ValueError(f'unknown obligation: {obligation_id!r}')
    store = w.get('world_dictionaries', {}).get(holder)
    if store is None or entry_id not in store['entries']:
        raise ValueError(f'unknown dictionary entry: {entry_id!r}')
    view = {'obligation': obligation_id, 'holder': holder,
            'entry': entry_id, 'mode': record_mode(w, holder),
            'state': 'readable'}
    w.setdefault('world_obligation_views', {})[obligation_id] = view
    return view


def _refresh_views(w, holder):
    for view in w.get('world_obligation_views', {}).values():
        if view['holder'] != holder or view['state'] == 'extinguished':
            continue
        store = w.get('world_dictionaries', {}).get(holder)
        present = store is not None and view['entry'] in store['entries']
        if present:
            view['state'] = 'readable'
        elif view['mode'] == 'constitutive':
            view['state'] = 'extinguished'
        else:
            view['state'] = 'residual'


def read_in_world(w, obligation_id):
    """How the obligation reads inside the world.

    Returns (state, record): ('direct', record) when no compressed
    view exists, ('decoded', record) when the view's dictionary entry
    is present, ('residual', None) when the entry is lost under an
    evidential record (the obligation stands but cannot be read or
    proved inside the world), and ('extinguished', None) when the
    entry is lost under a constitutive record.
    """
    _require(w)
    view = w.get('world_obligation_views', {}).get(obligation_id)
    record = _obligation(w, obligation_id)
    if view is None:
        return ('direct', deepcopy(record))
    if view['state'] == 'readable':
        return ('decoded', deepcopy(record))
    return (view['state'], None)


# --- sweep --------------------------------------------------------------------

def apply(w):
    """Synchronize world records with archive loss and settle the
    consequences of dictionary loss.  Idempotent; returns the views
    whose state changed in this call ([] when the flag is off).

    Archive loss (P4) takes the institution's dictionary with it:
    when the recorded archive is a loss stub, the dictionary entries
    are dropped.  A view that turns constitutive-extinguished here
    appends the 'extinguished' state row to the obligation's record
    -- the institution's own recorded rule acting, not a substrate
    implication of loss.
    """
    if not enabled(w):
        return []
    archives = w.get('institution_archives', {})
    for holder in sorted(archives):
        if archives[holder].get('lost'):
            store = w.get('world_dictionaries', {}).get(holder)
            if store is not None and store['entries']:
                store['entries'] = {}
    changed = []
    for obligation_id in sorted(w.get('world_obligation_views', {})):
        view = w['world_obligation_views'][obligation_id]
        before = view['state']
        _refresh_views(w, view['holder'])
        settled = view['state'] != before
        if view['state'] == 'extinguished':
            record = _obligation(w, obligation_id)
            if record is not None and record['states'] \
                    and record['states'][-1]['state'] != 'extinguished':
                record['states'].append(
                    {'state': 'extinguished', 'period': w['period']})
                settled = True
        if settled:
            changed.append(obligation_id)
    return changed
