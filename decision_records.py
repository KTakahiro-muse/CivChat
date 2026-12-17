"""Symmetric decision records for institution motions (B-2).

One record per resolved motion, holding one row per party -- proposer,
supporters, opponents -- in the same shape for all of them: their stance,
whether that stance was adopted, and the emotion that arose. The form
follows the U11 decision-trace conventions (closed key sets, validation,
no free-text grounds, a write-only store keyed by period, pure readers),
but the schema is its own: U11 traces describe an individual's choice
among alternatives, while these records describe every party to a
collective decision, so the trace schema is reused as a form, not as a
data structure.

The emotion column is filled by the default profile (the current
constants): the label palette that emotions.palette assigns to the
decision context, GOOD when the party's stance was adopted and BAD when
it was not, via the existing 'success' convention of the palette
function. No label is assigned by narrative, no draw is made, and no RNG
is consumed; bearer traits individualize this column only from P9 on.

Records are written only when history_base recording is enabled, never
call rng or the event log, and are never read by simulation code.
"""

from copy import deepcopy

import emotions
import history_base
import residuals

VERSION = 1
STANCES = ('propose', 'support', 'oppose')
KEYS = {'version', 'period', 'institution', 'motion_id', 'field', 'value',
        'passed', 'yes', 'no', 'parties', 'refs'}
PARTY_KEYS = {'actor', 'stance', 'adopted', 'emotion'}
FORBIDDEN = {'reason', 'narrative', 'speech', 'self_description',
             'interpretation'}


def _emotion(adopted):
    palette = emotions.palette({'kind': 'institution_vote',
                                'success': bool(adopted)})
    return {'labels': list(palette), 'profile': 'default'}


def validate(record):
    if not isinstance(record, dict):
        raise ValueError('decision record must be an object')
    extra = set(record) - KEYS
    if extra:
        raise ValueError(f'unknown decision record keys: {sorted(extra)}')
    if FORBIDDEN & set(record):
        raise ValueError('decision records carry no free-text grounds')
    missing = KEYS - set(record)
    if missing:
        raise ValueError(f'missing decision record keys: {sorted(missing)}')
    if record['version'] != VERSION:
        raise ValueError('unsupported decision record version')
    if not isinstance(record['period'], int):
        raise ValueError('decision record period must be an int')
    if not isinstance(record['passed'], bool):
        raise ValueError('decision record passed must be a bool')
    parties = record['parties']
    if not parties:
        raise ValueError('decision record needs at least one party')
    for party in parties:
        if not isinstance(party, dict) or set(party) != PARTY_KEYS:
            raise ValueError('party rows have actor/stance/adopted/emotion')
        if party['stance'] not in STANCES:
            raise ValueError(f"unknown stance: {party['stance']!r}")
        if not isinstance(party['adopted'], bool):
            raise ValueError('party adopted must be a bool')
        emotion = party['emotion']
        if not isinstance(emotion, dict) or set(emotion) != {'labels', 'profile'}:
            raise ValueError('emotion must be labels + profile')
        if emotion['profile'] != 'default':
            raise ValueError('P1 records use the default emotion profile')
        if not emotion['labels'] or not set(emotion['labels']) <= set(emotions.ALL):
            raise ValueError('emotion labels must come from the current vocabulary')
    if sum(p['stance'] == 'propose' for p in parties) != 1:
        raise ValueError('exactly one proposer row per decision record')
    for ref in record['refs']:
        history_base.validate_ref_shape(ref)
    return record


def build(w, institution_id, mid, motion, members, votes, passed, period):
    """Assemble the symmetric record from a resolved vote.

    members and votes are the parallel lists governance.vote computed;
    nothing is recomputed or redrawn here.
    """
    parties = []
    proposer = motion['actor']
    parties.append({'actor': proposer, 'stance': 'propose',
                    'adopted': bool(passed), 'emotion': _emotion(passed)})
    for k, voted_yes in zip(members, votes):
        if k == proposer:
            continue
        adopted = bool(passed) if voted_yes else not passed
        parties.append({'actor': k,
                        'stance': 'support' if voted_yes else 'oppose',
                        'adopted': bool(adopted),
                        'emotion': _emotion(adopted)})
    record = {'version': VERSION, 'period': period,
              'institution': institution_id, 'motion_id': mid,
              'field': motion['field'], 'value': motion['value'],
              'passed': bool(passed),
              'yes': sum(1 for v in votes if v),
              'no': sum(1 for v in votes if not v),
              'parties': parties,
              'refs': history_base.motion_refs(w, mid)}
    return validate(record)


def record(w, entry):
    validate(entry)
    stored = deepcopy(entry)
    w.setdefault('decision_records', {}).setdefault(
        str(stored['period']), []).append(stored)
    # The residual port (B-2): decision records also accumulate, under
    # their own kind, in the U16 residual layer as material for later
    # stages. The full record stays here; the residual row is a pointer.
    residuals.append(
        w, site='governance', kind='decision_record',
        ref={'motion_id': stored['motion_id'],
             'institution': stored['institution']},
        reason='passed' if stored['passed'] else 'rejected',
        payload={'yes': stored['yes'], 'no': stored['no'],
                 'parties': len(stored['parties'])})
    return deepcopy(stored)


def record_vote(w, institution_id, mid, motion, members, votes, passed,
                period):
    return record(w, build(w, institution_id, mid, motion, members, votes,
                           passed, period))


# --- Readers -------------------------------------------------------------

def records(w, period=None):
    stored = w.get('decision_records', {})
    rows = []
    for key in sorted(stored, key=lambda value: int(value)):
        if period is not None and int(key) != period:
            continue
        rows.extend(deepcopy(stored[key]))
    return rows


def for_motion(w, mid):
    return [row for row in records(w) if row['motion_id'] == mid]


def for_actor(w, actor):
    return [row for row in records(w)
            if any(p['actor'] == actor for p in row['parties'])]
