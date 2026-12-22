"""Prices and activity costs, generalized (N6).

Design: next-package design section 3.6 and plan section 1.7, unit
N6. This unit is an expression and settlement layer (a substrate,
like econ_base): it has no season sweep and changes no existing
behaviour. With the flag off nothing is recorded; with the flag on
but no price records, the current fixed-price behaviour is exactly
what the rest of the world still does -- the layer only offers the
generalized form to whoever adopts it.

Prices. A price is a record of an exchange condition between
objects: "for 1 unit of A, this much of B" (ledger #66). Records are
kept per scope (an institution id, or 'world'):

    {'scope': scope, 'give': object, 'get': object,
     'rate': units of get per 1 unit of give, 'period': p}

A single-medium price table -- the familiar "price of X is n" --
exists only when a medium stands. unit_prices() therefore takes the
medium as a premise parameter and, when the scope carries a medium
designation (N5's 'settle' function), refuses to read the table
in any other medium: the dependence on the medium layer is a
parameter reference only (this module reads designations; it never
creates or revokes them).

A supply/demand repricing rule is provided as a function
(adjust_for_supply_demand): given a recorded condition and a
snapshot of offered/wanted quantities it recomputes the rate.
Adopting the rule is a motion's business; nothing here fires it
automatically.

Activity costs. A cost is a denominated requirement, not a nominal
amount (ledger #67):

    {'kind': 'cash', 'amount': cents}
    {'kind': 'object', 'object': oid, 'amount': units}
    {'kind': 'time', 'amount': hours}

pay_cost() pays a cost in its own denomination: cash through
api.pay, objects through econ_base.transfer_inventory, time by
drawing on the actor's hours. The nominal-amount premise is lifted
at this expression layer: the existing governance 'dues' integer is
read through dues_cost() as an amount in the default medium (N3),
one denomination among others; governance.valid itself is not
changed (see the N6 start declaration in the plan, section 4).
"""

from decimal import Decimal

import econ_base
import media

VERSION = 1

COST_KINDS = ('cash', 'object', 'time')


def configure(w, on=True):
    if on:
        w['prices_version'] = VERSION
        w.setdefault('prices', {'version': VERSION, 'records': []})
    else:
        w.pop('prices_version', None)


def enabled(w):
    return w.get('prices_version', 0) >= VERSION


def _records(w):
    return w['prices']['records']


# --- price records ---------------------------------------------------------

def record_price(w, scope, give, get, rate):
    if not enabled(w):
        raise ValueError('prices are not enabled in this world')
    if rate <= 0:
        raise ValueError('an exchange rate must be positive')
    row = {'scope': scope, 'give': give, 'get': get,
           'rate': round(float(rate), 6), 'period': w['period'] + 1}
    _records(w).append(row)
    return row


def exchange_rate(w, scope, give, get):
    """The latest recorded rate for give -> get in scope, or the
    reciprocal of the reverse record, or None."""
    if not enabled(w):
        return None
    direct = None
    reverse = None
    for row in _records(w):
        if row['scope'] != scope:
            continue
        if row['give'] == give and row['get'] == get:
            direct = row['rate']
        elif row['give'] == get and row['get'] == give:
            reverse = row['rate']
    if direct is not None:
        return direct
    if reverse is not None:
        return round(1.0 / reverse, 6)
    return None


def designated_medium(w, scope):
    """The medium designated for settlement in this scope, if the
    scope is an institution with a medium stance (N5). Read-only
    parameter reference to the media layer."""
    g = w.get('institutions', {}).get(scope)
    if g is None:
        return None
    return media.current_medium(w, g, 'settle')


def unit_prices(w, scope, medium):
    """The price table of scope read in `medium`: {object: rate of
    medium per 1 unit of object}. Only readable when a medium
    stands: with a designation in force, `medium` must be the
    designated object; without any designation and without records
    denominated in `medium`, the table is empty rather than
    invented."""
    if not enabled(w):
        return {}
    designated = designated_medium(w, scope)
    if designated is not None and medium != designated:
        raise ValueError(
            f'scope {scope!r} settles in {designated!r}; a price table '
            f'in {medium!r} does not exist')
    table = {}
    for row in _records(w):
        if row['scope'] == scope and row['get'] == medium:
            table[row['give']] = row['rate']
    return table


def adjust_for_supply_demand(w, scope, give, get, offered, wanted):
    """The supply/demand repricing rule, as an instrument: recompute
    the recorded rate from a snapshot (rate scales with
    wanted/offered, bounded to [0.25x, 4x] per application) and
    record the new condition. Returns the new rate, or None when no
    condition is recorded. Adoption of this rule is a motion's
    business; the function only exists to be adopted."""
    rate = exchange_rate(w, scope, give, get)
    if rate is None or offered <= 0 or wanted <= 0:
        return None
    factor = max(0.25, min(4.0, wanted / offered))
    new_rate = round(rate * factor, 6)
    record_price(w, scope, give, get, new_rate)
    return new_rate


def settle_at_price(w, api, buyer, seller, give_object, give_units, scope):
    """Settle a purchase at the recorded exchange condition: the
    buyer hands over give_units of give_object and receives the
    counter-object amount the condition implies. Both legs move or
    neither does. Returns the counter amount, or None when no
    condition is recorded or a leg cannot move."""
    if not enabled(w):
        return None
    records = [r for r in _records(w)
               if r['scope'] == scope and r['give'] == give_object]
    if not records:
        return None
    row = records[-1]
    # The recorded rate is a decimal rounded to 6 places; multiply
    # in decimal so float representation error (100 * 0.57 =
    # 56.999...) does not shave a unit off the counter amount.
    counter_units = int(Decimal(give_units) * Decimal(str(row['rate'])))
    if counter_units <= 0:
        return None
    if not econ_base.transfer_inventory(w, buyer, seller, give_object,
                                        give_units):
        return None
    if not econ_base.transfer_inventory(w, seller, buyer, row['get'],
                                        counter_units):
        econ_base.transfer_inventory(w, seller, buyer, give_object,
                                     give_units)
        return None
    return counter_units


# --- activity costs ----------------------------------------------------------

def validate_cost(cost):
    if not isinstance(cost, dict) or cost.get('kind') not in COST_KINDS:
        return False
    amount = cost.get('amount')
    if type(amount) is not int or amount < 0:
        return False
    if cost['kind'] == 'object':
        return isinstance(cost.get('object'), str) and bool(cost['object'])
    return set(cost) <= {'kind', 'amount'}


def dues_cost(g):
    """The existing dues integer, read as a denominated cost: an
    amount of cash (the default medium of N3)."""
    return {'kind': 'cash', 'amount': int(g.get('dues', 0))}


def pay_cost(w, api, actor, payee, cost):
    """Pay a denominated cost from actor to payee. Cash goes through
    api.pay, objects through the inventory transfer, time draws on
    the actor's hours (paid to no one: the payee is the schedule).
    Returns True when the cost was paid in full."""
    if not validate_cost(cost):
        raise ValueError(f'invalid cost: {cost!r}')
    amount = cost['amount']
    if amount == 0:
        return True
    if cost['kind'] == 'cash':
        return bool(api.pay(w, actor, payee, amount, '活動費用'))
    if cost['kind'] == 'object':
        return econ_base.transfer_inventory(w, actor, payee,
                                            cost['object'], amount)
    holder = w['actors'][actor]
    if holder.get('hours', 0) < amount:
        return False
    holder['hours'] -= amount
    return True
