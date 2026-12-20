"""Stance adoption proposer: the missing driver for ADOPT_STANCE.

Origin: the I3/I4 zero-activity triage (2026-12-20). The stance
instrument (stances.py, P6a) only ever adopts through a governance
motion, and no production code path ever proposed an adoption --
adoptions existed only in tests, so the dissonance detection (P6c)
and the constraint tools (P7), both gated on a current stance,
could never fire. This module builds the candidates; the proposal
itself is an ordinary governance motion and the vote still decides
(ledger #39: aggregated statistics never make a stance official on
their own -- proposing is not adopting).

Shape (start declaration, 2026-12-20):

- The proposer is governance.endogenous_motion: this module only
  assembles candidates (pure reads, no state change, no RNG) and
  governance runs its own cooldown / probability / propose() for
  the dedicated stance segment. No new drive point, no new
  season_end, no engine wiring.
- Hypothesis candidate (the I3 front end): the institution has no
  current hypothesis stance, and a strict majority of the members
  who hold a belief store (at least MIN_SHARERS members) share the
  same active (domain_key, form). The motion carries the full form
  -- only the full form engages the P6b store/transmission and the
  P6c detection gate. The identifier is derived deterministically
  from domain and form (J5), so a repeat proposal of the same
  content is recognisable by string equality.
- Tool candidates (the I4 front end), built only from the closed
  constraint_tools.CATALOG schema and only while the institution
  has no current tool stance, in a fixed priority order:
  motion_fee (motion activity in the recent window), review_cycle
  (institution age), dissonance_fine (an open dissonance exists;
  the enforcer is the proposing member). Fixed catalog defaults
  (J3) keep the causal reading clean.
- Priority is fixed, not drawn: hypothesis, then motion_fee, then
  review_cycle, then dissonance_fine. The hypothesis adoption is
  the prerequisite of every downstream path, so it opens first.

Flag: --stance-proposals (year0, requires --stances). Species (i)
experimental variable: with the flag off, enabled() is False,
governance never calls candidates(), no RNG is drawn and the
last_stance_proposal state key is never created, so flag-off
trajectories are bit-identical to before. The new premises this
unit introduces (thresholds, cooldown, probability, catalog
defaults below) are fixed constants, registered in the assumptions
ledger (entry #79) and the constant inventory.
"""

import dissonance
import history_base
import stances

VERSION = 1

# Dedicated segment cadence (governance reads these; the segment is
# separate from the ordinary endogenous pool on purpose, so stance
# proposals cannot be crowded out by the ordinary lottery).
COOLDOWN = 4
PROBABILITY = 0.6
DUPLICATE_WINDOW = 8

# Hypothesis sharing threshold: strict majority of belief holders,
# and at least this many sharers (J2).
MIN_SHARERS = 2
MAX_EVIDENCE_REFS = 3

# Tool triggers and catalog defaults (J3: fixed values).
MOTION_FEE_AMOUNT = 10
MOTION_FEE_MIN_MOTIONS = 4
MOTION_FEE_WINDOW = 4
REVIEW_CYCLE_SEASONS = 8
REVIEW_CYCLE_MIN_AGE = 8
DISSONANCE_FINE_AMOUNT = 10


# --- flag -----------------------------------------------------------------

def configure(w, on=True):
    if type(on) is not bool:
        raise ValueError('stance-proposals flag must be a bool')
    if on:
        w['stance_proposals_version'] = VERSION
    else:
        w.pop('stance_proposals_version', None)


def enabled(w):
    return w.get('stance_proposals_version', 0) >= VERSION \
        and stances.enabled(w)


# --- candidates (pure: reads only, no state change, no RNG) ---------------

def _hypothesis_candidate(w, g, members):
    if stances.current_stance(w, g, 'hypothesis') is not None:
        return None
    beliefs = w.get('beliefs', {})
    stores = [(k, beliefs[k]) for k in members if k in beliefs]
    if len(stores) < MIN_SHARERS:
        return None
    shared = {}
    for k, store in stores:
        for domain, hyp_id in store.get('active', {}).items():
            hyp = store.get('hypotheses', {}).get(hyp_id)
            if hyp is None:
                continue
            key = (domain, tuple(hyp['form']))
            shared.setdefault(key, []).append(k)
    best = None
    for (domain, form), sharers in sorted(shared.items()):
        if len(sharers) >= MIN_SHARERS \
                and len(sharers) * 2 > len(stores):
            if best is None or len(sharers) > len(best[2]):
                best = (domain, form, sharers)
    if best is None:
        return None
    domain, form, sharers = best
    first, second = form
    evidence = []
    for k in sharers:
        stats = beliefs[k].get('calib', {}).get(domain) or {}
        for event_id in stats.get('recent_refs', []):
            if event_id not in evidence:
                evidence.append(event_id)
    evidence = evidence[-MAX_EVIDENCE_REFS:]
    content = {
        'hypothesis': f'endogenous:{domain}:{first},{second}',
        'form': [first, second],
        'domain_key': domain,
        'evidence_refs': evidence,
    }
    value = {'action': 'adopt', 'type': 'hypothesis', 'content': content}
    refs = [history_base.event_ref(event_id, 'evidence')
            for event_id in evidence]
    return (value, 'endogenous:stance_hypothesis', refs)


def _motion_fee_candidate(w, g, p):
    recent = [m for m in g.get('motions', [])
              if p - m['period'] < MOTION_FEE_WINDOW]
    if len(recent) < MOTION_FEE_MIN_MOTIONS:
        return None
    value = {'action': 'adopt', 'type': 'tool',
             'content': {'tool': 'motion_fee',
                         'params': {'amount': MOTION_FEE_AMOUNT}}}
    return (value, 'endogenous:stance_tool:motion_fee', [])


def _review_cycle_candidate(w, g, p):
    if p - g.get('formed', p) < REVIEW_CYCLE_MIN_AGE:
        return None
    value = {'action': 'adopt', 'type': 'tool',
             'content': {'tool': 'review_cycle',
                         'params': {'seasons': REVIEW_CYCLE_SEASONS}}}
    return (value, 'endogenous:stance_tool:review_cycle', [])


def _dissonance_fine_candidate(w, g, rid, actor):
    if actor is None:
        return None
    if not dissonance.open_dissonances(w, institution=rid):
        return None
    value = {'action': 'adopt', 'type': 'tool',
             'content': {'tool': 'dissonance_fine',
                         'params': {'amount': DISSONANCE_FINE_AMOUNT},
                         'enforcer': actor}}
    return (value, 'endogenous:stance_tool:dissonance_fine', [])


def _already_proposed(g, value, p):
    """Same (type, content) stance motion inside the duplicate window."""
    for m in g.get('motions', []):
        if m['field'] == 'stance' and m['value'] == value \
                and p - m['period'] < DUPLICATE_WINDOW:
            return True
    return False


def candidates(w, g, rid, members, actor=None):
    """Adoption candidates for one institution, in priority order.

    Returns a list of (value, origin, refs) triples shaped for
    governance.propose(w, api, actor, rid, 'stance', value, origin,
    refs=refs). Pure: reads the world only -- no state change, no
    RNG. `actor` is the member who would propose (the endogenous
    leader); it is only used as the dissonance_fine enforcer.
    """
    if not enabled(w):
        return []
    p = w['period'] + 1
    out = []
    hyp = _hypothesis_candidate(w, g, members)
    if hyp is not None:
        out.append(hyp)
    if 'tool' in stances.CONTENT_TYPES \
            and stances.current_stance(w, g, 'tool') is None:
        for candidate in (_motion_fee_candidate(w, g, p),
                          _review_cycle_candidate(w, g, p),
                          _dissonance_fine_candidate(w, g, rid, actor)):
            if candidate is not None:
                out.append(candidate)
    return [(value, origin, refs) for value, origin, refs in out
            if not _already_proposed(g, value, p)]
