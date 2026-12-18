"""Rule outcomes as experience (L1-experience, provisional).

Roadmap position: the L-stage slice registered as "L1-experience
(provisional)" -- L1.1 (experience formation) and L1.3
(experience-based judgment) of the L roadmap, corresponding to Q6
answer #4. The formal adoption of the L stage itself stays a
separate, later judgment (plan status item 14); this unit is its
advance implementation and does not wire anything into governance
voting.

Formation (L1.1). Rule outcomes enter a person's experience field
(w['rule_experience'][actor]) only when the base layer recorded
them with their parties (ledger #76) -- an unrecorded outcome is
not an experience:

  * votes: every party of a symmetric decision record
    (decision_records) gains a 'vote' entry carrying their stance
    (propose / support / oppose), whether their side was adopted,
    and the record's refs (which include precedent references when
    the motion carried them: a precedent adjustment is experienced
    as part of the vote, since the base layer keeps no per-party
    adjustment record of its own).
  * institution lifecycle: members of an institution in the period
    it dissolves or merges gain a 'dissolved' / 'merged' entry.
    (Founding is not a source: the base layer records no founding
    period on the institution; see the start declaration.)
  * archive loss: when history_loss records an 'archive_lost'
    entry, the institution's members gain an 'archive_lost' entry.
  * belief loss: when history_loss records a 'belief_lost' entry,
    the people still holding hypotheses taught by the deceased gain
    a 'teacher_lost' entry. The deceased's own field closes with
    them.

A source whose layer is off contributes nothing; that absence is a
condition of the world, recorded by the missing entries themselves.

Judgment (L1.3). disposition() reads a person's experience into a
summary a judgment can use: counts by kind, the share of votes in
which the person's side was adopted, and the adoption rate of
their own proposals (smoothed, bounded in [0, 1]). Whether any
decision procedure should consume this summary is the L stage's
own adoption question, deliberately not answered here.
"""

import decision_records
import learning

VERSION = 1


def configure(w, on=True):
    if on:
        w['rule_experience_version'] = VERSION
        w.setdefault('rule_experience', {})
        w.setdefault('rule_experience_state', {
            'version': VERSION, 'seen_votes': [],
            'seen_closures': [], 'seen_losses': 0})
    else:
        w.pop('rule_experience_version', None)


def enabled(w):
    return w.get('rule_experience_version', 0) >= VERSION \
        and learning.enabled(w)


def _field(w, actor):
    return w['rule_experience'].setdefault(actor, [])


def _append(w, actor, kind, period, refs, detail):
    entry = {'kind': kind, 'period': period, 'refs': list(refs),
             'detail': detail}
    _field(w, actor).append(entry)
    return entry


def _vote_entries(w, period):
    state = w['rule_experience_state']
    made = 0
    for record in decision_records.records(w, period=period):
        mid = record['motion_id']
        if mid in state['seen_votes']:
            continue
        state['seen_votes'].append(mid)
        for party in record['parties']:
            _append(w, party['actor'], 'vote', period, record['refs'], {
                'institution': record['institution'], 'motion_id': mid,
                'field': record['field'], 'stance': party['stance'],
                'adopted': party['adopted'], 'passed': record['passed']})
            made += 1
    return made


def _lifecycle_entries(w, period):
    state = w['rule_experience_state']
    made = 0
    for rid in sorted(w.get('institutions', {})):
        g = w['institutions'][rid]
        if g.get('closed') != period:
            continue
        if g.get('status') not in ('dissolved', 'merged'):
            continue
        if rid in state['seen_closures']:
            continue
        state['seen_closures'].append(rid)
        for member in g.get('members', []):
            _append(w, member, g['status'], period, [], {
                'institution': rid, 'reason': g.get('close_reason')})
            made += 1
    return made


def _loss_entries(w, period):
    state = w['rule_experience_state']
    log_rows = w.get('history_loss_log', [])
    fresh = log_rows[state['seen_losses']:]
    state['seen_losses'] = len(log_rows)
    made = 0
    for row in fresh:
        if row.get('kind') == 'archive_lost':
            rid = row.get('institution') or row.get('holder')
            g = w.get('institutions', {}).get(rid or '')
            if g is None:
                continue
            for member in g.get('members', []):
                _append(w, member, 'archive_lost', period, [],
                        {'institution': rid})
                made += 1
        elif row.get('kind') == 'belief_lost':
            deceased = row.get('holder')
            for holder_id in sorted(w.get('beliefs', {})):
                if holder_id == deceased:
                    continue
                store = w['beliefs'][holder_id]
                if store.get('holder_kind') != 'person':
                    continue
                taught = [h for h in store['hypotheses'].values()
                          if h.get('taught_from') == deceased]
                if taught:
                    _append(w, holder_id, 'teacher_lost', period, [],
                            {'teacher': deceased,
                             'hypotheses': [h['hyp_id'] for h in taught]})
                    made += 1
    return made


def formation_sweep(w, rng, log, api):
    if not enabled(w):
        return {}
    period = w['period'] + 1
    return {'votes': _vote_entries(w, period),
            'lifecycle': _lifecycle_entries(w, period),
            'losses': _loss_entries(w, period)}


def experience_of(w, actor):
    return list(w.get('rule_experience', {}).get(actor, []))


def disposition(w, actor):
    """The L1.3 readout: what a judgment could see of a person's
    rule experience. Bounded shares, no hidden state."""
    entries = experience_of(w, actor)
    counts = {}
    for entry in entries:
        counts[entry['kind']] = counts.get(entry['kind'], 0) + 1
    votes = [e for e in entries if e['kind'] == 'vote']
    proposals = [e for e in votes if e['detail']['stance'] == 'propose']
    adopted_share = (sum(1 for e in votes if e['detail']['adopted'])
                     / len(votes)) if votes else None
    proposal_rate = None
    if proposals:
        raw = sum(1 for e in proposals if e['detail']['adopted']) \
            / len(proposals)
        proposal_rate = round((raw * len(proposals) + 0.5)
                              / (len(proposals) + 1), 6)
    return {'counts': counts, 'votes': len(votes),
            'adopted_share': adopted_share,
            'proposal_rate': proposal_rate}


def season_end(w, rng, log, api):
    return formation_sweep(w, rng, log, api)
