"""Explicit causal binding for published norm claims (T5, package F3).

Design: the confirmed default form for T5 (plan section 1.9) -- a
published claim has a causal effect only when it is bound to an
(activity, direction) pair; a claim with no binding is a record with
no effect, and that fact must be visible in the record itself.

Before T5, the binding existed only implicitly: the publish_norm
effect in causal_rules stored any free-text claim in an actor's
beliefs, while the one consumer that turns beliefs into an activity
bias (ordinary_innovation.norm_bias) only counts claims whose text is
a key of the world's ordinary_norms registry and whose registered
activities include the activity in question. A claim that is not a
registry key -- for example the mechanism catalog's rest-request
claim (audit answer 2, Q7-6) -- therefore spread and was counted as
culture, but never moved any activity: the suggested effect did not
exist (audit answer 2, Q4 L4c).

This module makes that path explicit, following the
governance_boundary.py pattern (T3):

- Flag: ``norm_claims_version >= 1`` in the world dict. With the flag
  off, publish_norm keeps the exact pre-T5 behaviour (no binding field
  on beliefs, no extra log fields, no extra state, no RNG
  consumption), so every flag-off golden digest is unchanged.
- With the flag on, publish_norm annotates each newly stored belief
  with its binding: ``binding`` is a dict of the bound activities and
  the direction (the sign of the published stance), or ``None`` when
  the claim is not bound to any activity -- the visible form of
  "a record with no effect". The creation log line also carries
  ``linked`` so the distinction is visible in the event record.
- The binding source is the ordinary_norms registry, the same source
  norm_bias already consults: this module names the path, it does not
  invent a second one. norm_bias itself is unchanged, so a linked
  claim's bias contribution is exactly the pre-T5 one and an unlinked
  claim's is exactly zero.
"""

VERSION = 1


def enabled(w):
    return w.get('norm_claims_version', 0) >= VERSION


def configure(w, on):
    if on:
        w['norm_claims_version'] = VERSION
    else:
        w.pop('norm_claims_version', None)


def activities_for(w, claim):
    """Activities a claim is bound to, per the ordinary_norms registry.

    Returns an empty list for an unbound claim (free text that is not
    a registry key, or a registry entry without activities).
    """
    norm = w.get('ordinary_norms', {}).get(claim)
    if not norm:
        return []
    activities = norm.get('activities')
    if activities is None:
        activity = norm.get('activity')
        activities = [activity] if activity else []
    return list(activities)


def binding_for(w, claim, stance):
    """The (activities, direction) binding of a claim, or None.

    Direction is the sign of the stance the claim was published with:
    +1 supports the activity, -1 opposes it, 0 is neutral. A claim
    with no bound activity has no binding regardless of stance.
    """
    activities = activities_for(w, claim)
    if not activities:
        return None
    direction = 1 if stance > 0 else -1 if stance < 0 else 0
    return dict(activities=activities, direction=direction)
