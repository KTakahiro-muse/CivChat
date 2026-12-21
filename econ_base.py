"""Generalized econ substrate, behaviour layer (N3).

Position in the next package design (revised design, 2026-12-17):

- Section 3.1: transfers are recorded as who moved what to whom; the
  resource ledger closes per resource kind, and no common value unit is
  needed anywhere in the substrate.
- Section 3.2: an exchange is a bundle of typed-item legs (resource /
  time / obligation); the vessel fixes no kind of consideration.
- Section 3.3: obligations carry their settlement denomination as a
  choice -- in kind (a specified resource), a medium, labour (hours),
  or the current currency. The ledger itself is denomination-blind.
- Section 7.2 stage 3 (generalization of the substrate): resource-
  denominated transfers and obligation settlement denominations are
  enabled here as actual behaviour, on top of the record-only vessels
  of N1 (econ_records). The current currency is re-expressed on the
  generalized substrate as the default medium that is accepted
  everywhere (DEFAULT_MEDIUM); stage 4 (the intermediate gate,
  reproduction of the current world) checks that a world driven only
  through the defaults behaves identically to the pre-generalization
  world.

The substrate itself holds no quantity of value: no common unit, no
price, no exchange rate, no score. A transfer moves a single typed
item (the econ_records item forms) exactly as denominated, and never
converts between kinds. This module consumes no RNG and emits no
events of its own; the currency leg goes through engine.execute_pay,
whose payment event is the current behaviour, unchanged.
"""

import math

import econ_records

VERSION = 1

# Same vocabulary as the N1 record layer (econ_records.DENOMINATIONS).
DENOMINATIONS = econ_records.DENOMINATIONS

# The current currency, re-expressed as the default medium: the
# denomination 'medium' resolves to this, everywhere, until a later
# stage lets a world specify a different medium.
DEFAULT_MEDIUM = 'currency'


# --- flag -----------------------------------------------------------------

def enabled(w):
    return w.get('econ_base_version', 0) >= VERSION


def configure(w, on=True):
    if type(on) is not bool:
        raise ValueError('econ base flag must be a bool')
    if on:
        w['econ_base_version'] = VERSION
    else:
        w.pop('econ_base_version', None)


# --- denominations ----------------------------------------------------------

def resolve_medium(denomination):
    """Resolve a denomination to the concrete kind that moves.

    Only 'medium' is indirect: it names whatever the default medium is
    (currently the current currency). Every other denomination already
    names what moves and resolves to itself.
    """
    return DEFAULT_MEDIUM if denomination == 'medium' else denomination


def default_denomination(kind):
    """The denomination the current code already settles `kind` in,
    declared as the default: loans settle in kind (the object is
    returned); every other obligation kind settles in the current
    currency."""
    return 'in_kind' if kind == 'loan' else 'currency'


# --- items ------------------------------------------------------------------

def time_item(hours):
    if isinstance(hours, bool) or not isinstance(hours, (int, float)) \
            or not math.isfinite(hours) or hours < 0:
        raise ValueError('time item needs finite nonnegative hours')
    return {'type': 'time', 'hours': hours}


def _checked_units(units):
    """The unit count of an object transfer, validated at the
    substrate's entrances. A non-positive count is not a small
    transfer: with no check, a negative count ran the move
    backwards (the owner gained, the recipient lost, and stock
    could go negative), and no conservation check on totals can
    see that. The record layer's object_item already requires a
    positive int; the behaviour layer now requires the same."""
    if type(units) is not int or units < 1:
        raise ValueError('object transfer needs a positive unit count')
    return units


# --- transfers ----------------------------------------------------------------

def _move_object(w, frm, to, oid, units):
    _checked_units(units)
    o = w['objects'][oid]
    if o['owner'] != frm or o['units'] < units:
        return False
    # Resolve the destination (and the list the move appends to)
    # before anything is taken from the source: a missing recipient
    # used to raise after the owner's stock had already been
    # decremented, so the units vanished with no transfer taking
    # place. Raising here leaves the world exactly as it was.
    b = w['actors'][to]
    known = b['known_objects']
    o['units'] -= units
    if oid not in known:
        known.append(oid)
    # purchased object remains usable after seller stock decreases
    b['inventory'] = b.get('inventory', {})
    b['inventory'][oid] = b['inventory'].get(oid, 0) + units
    return True


def transfer(w, api, frm, to, item, reason):
    """Move one typed item from `frm` to `to`; True when it moved.

    `api` is the engine module (passed in, as contracts receive it, so
    this layer keeps no engine import of its own). No RNG is consumed
    and no event is emitted here; the currency leg's payment event is
    emitted by execute_pay, exactly as the current pay path emits it.
    """
    kind = item.get('type') if isinstance(item, dict) else None
    if kind == 'currency':
        return api.execute_pay(w, frm, to, item['cents'], reason)
    if kind == 'object':
        return _move_object(w, frm, to, item['object'], item['units'])
    if kind == 'time':
        # Validate through time_item: a raw dict carrying NaN
        # hours would otherwise pass every comparison below
        # (NaN compares False to everything) and subtract NaN
        # into the actor's available time.
        hours = time_item(item['hours'])['hours']
        a = w['actors'][frm]
        if a['hours'] < hours:
            return False
        # Time is not stored: spending it is the transfer.
        a['hours'] -= hours
        return True
    if kind == 'obligation':
        raise ValueError('the substrate does not move obligations; '
                         'issuing a claim is the contracts layer\'s work')
    raise ValueError(f'unknown item type: {kind!r}')


def transfer_object(w, frm, to, oid, units=1):
    """Move `units` of object `oid` out of its owner's stock (the
    object leg of engine.sell)."""
    return _move_object(w, frm, to, oid, units)


def transfer_inventory(w, frm, to, oid, units):
    """Move `units` of object `oid` between actors' inventories
    (settlement in kind, where what moves is what the debtor holds,
    not the object's owner stock)."""
    _checked_units(units)
    a = w['actors'][frm]
    inv = a.get('inventory', {})
    if inv.get(oid, 0) < units:
        return False
    # Same ordering as _move_object: resolve the destination before
    # the sender's holding is decremented, so settlement in kind to
    # a missing recipient raises with the holding untouched instead
    # of silently losing the units.
    b = w['actors'][to]
    inv[oid] -= units
    b['inventory'] = b.get('inventory', {})
    b['inventory'][oid] = b['inventory'].get(oid, 0) + units
    return True
