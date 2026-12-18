"""Execution boundary for governance rule changes (T3, D3).

Design: confirmed decision D3 (institution design memo, 2026-12-17) --
a rule change adopted by vote takes effect from the next execution
boundary, never immediately; whether a change is adopted is judged
under the procedure in force before the change; and the superseded
procedure is preserved as an immutable, append-only version. The
pre-T3 governance.vote violated all three points in one place: a
passed motion rewrote the live settings at once, so a motion later in
the same vote round was judged by the new vote_threshold (audit
answer 2, Q7-1), and no version of the old settings survived.

This module is the gate and the pure deferral machinery for the fix,
following the precedent.py pattern (P3):

- Flag: ``governance_boundary_version >= 1`` in the world dict. With
  the flag off, governance.vote keeps the exact pre-T3 behaviour
  (immediate application, no version records, no extra state, no RNG
  consumption), so every flag-off golden digest is unchanged.
- Deferral is a pure function of the round's outcomes: vote() collects
  the passed changes, judges every pending motion against the
  settings as they were when the round began, and only then applies
  the collected changes together, at the end of the vote round -- the
  season's decision boundary for that institution, before any later
  processing of the season (dissolution, mergers, new motions) and
  before the next season's dues/practice consumers run.
- Versions: each boundary application appends one entry to the
  institution's ``rule_versions`` list: the changes (field, old, new)
  and a deep-copied snapshot of the full settings after application.
  Entries are never mutated or removed by this module; the snapshot
  is a copy, so later changes cannot rewrite an earlier version.

No RNG is consumed anywhere in this module, and no event is emitted:
application itself is silent in the event stream exactly as the old
immediate write was (the institution_vote events are logged by
governance.vote per motion, unchanged).
"""

from copy import deepcopy

VERSION = 1


# --- flag -----------------------------------------------------------------

def enabled(w):
    return w.get('governance_boundary_version', 0) >= VERSION


def configure(w, on=True):
    if type(on) is not bool:
        raise ValueError('governance boundary flag must be a bool')
    if on:
        w['governance_boundary_version'] = VERSION
    else:
        w.pop('governance_boundary_version', None)


# --- boundary application ---------------------------------------------------

def apply_at_boundary(g, cfg, passed, period, apply_change):
    """Apply `passed` [(field, value), ...] to the institution at once
    and append the resulting rule version. `apply_change(g, cfg,
    field, value)` performs one field's live write (governance owns
    the field-specific side effects). Returns the appended version
    entry, or None when nothing passed. Pure bookkeeping apart from
    the apply_change calls: no RNG, no events, no reads of the world
    beyond `g` itself.
    """
    if not passed:
        return None
    changes = []
    for field, value in passed:
        changes.append(dict(field=field, old=deepcopy(cfg.get(field)),
                            new=deepcopy(value)))
        apply_change(g, cfg, field, value)
    versions = g.setdefault('rule_versions', [])
    entry = dict(version=len(versions) + 1, period=period,
                 changes=changes, settings=deepcopy(dict(cfg)))
    versions.append(entry)
    return entry
