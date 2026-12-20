"""Procedure versions and self-amendment (N12).

Design: next-package design section 8.4 and plan section 1.7, unit
N12. The foothold is (a')-3: stance version records already stamp
the vote threshold in force when they were adopted. A procedure is
therefore carried as the ADOPT_STANCE content type 'procedure', and
its stance chain *is* the procedure version chain.

Rules (ledger #70):
  * Versions are immutable, append-only records.
  * A change takes effect from the next execution boundary: a
    version adopted in period t governs the judging of motions
    submitted in periods > t. A motion is always judged under the
    procedure in force at the motion's own (submission) period --
    "judged at submission" is the rule this module implements
    (external review 2026-12-20, finding 6: the execution-round
    period never selects the procedure).
  * Whether a change was adopted is judged under the *old*
    procedure: the motion that adopts version n+1 is evaluated with
    version n's threshold (judge() reads the procedure in force at
    the motion's own period, which is the previous version by the
    boundary rule above).
  * The comparison is strict: a motion passes only when its support
    share is *greater than* the threshold, exactly the conventional
    cfg judgment in governance. A share equal to the threshold does
    not pass, with or without a version in force (external review
    2026-12-20, finding 3: judge() previously used >=, so adopting
    an equal-threshold version silently changed tie outcomes).
  * No retroactivity: judging a past motion always uses the version
    in force at that motion's period, however many versions have
    been adopted since. judge() is a pure read, so the adoption
    judgment of any past round can be reproduced exactly.

Two-layer preservation (ledger #71): the audit layer (the stance
chain itself, outside the world) keeps every version immutably.
The world-internal archive holds a mirror of the chain and can lose
versions (oldest first, the P4 capacity semantics; the capacity is
this module's parameter). When a version is missing from the world
archive, validity questions that turn on it are *unconfirmable
inside the world* -- recorded as a state by validity_view(), never
raised as an error.
"""

import copy

import stances

VERSION = 1

DEFAULT_PROCEDURE = {'vote_threshold': 0.5, 'source': 'default'}


def validate_procedure(content):
    if not isinstance(content, dict) \
            or not {'vote_threshold'} <= set(content) \
            or not set(content) <= {'vote_threshold', 'review_cooldown'}:
        return False
    threshold = content['vote_threshold']
    if not isinstance(threshold, (int, float)) \
            or not 0.0 < threshold <= 1.0:
        return False
    cooldown = content.get('review_cooldown')
    if cooldown is not None and (type(cooldown) is not int or cooldown < 0):
        return False
    return True


def _register():
    if 'procedure' not in stances.CONTENT_TYPES:
        stances.register_type(
            'procedure', scope_kinds=('members',),
            review_trigger=None, has_evaluation_axis=False,
            validate=validate_procedure,
            requires=lambda w: w.get('procedure_versions_version', 0)
            >= VERSION)


_register()


def configure(w, on=True, archive_capacity=None):
    if on:
        if not stances.enabled(w):
            raise ValueError(
                'procedure_versions requires stances '
                '(the version chain is a stance chain)')
        if archive_capacity is not None \
                and (type(archive_capacity) is not int
                     or archive_capacity < 0):
            raise ValueError(
                'procedure archive capacity must be a non-negative int')
        w['procedure_versions_version'] = VERSION
        state = w.setdefault('procedure_versions', {
            'version': VERSION,
            'params': {'archive_capacity': archive_capacity},
            'archive_mirror': {}, 'archive_losses': []})
        # Reconfiguration takes effect (large review 2026-12-20,
        # U-30): a later configure call updates the capacity instead
        # of being silently dropped by setdefault.
        state.setdefault('params', {})['archive_capacity'] = \
            archive_capacity
    else:
        w.pop('procedure_versions_version', None)


def enabled(w):
    return w.get('procedure_versions_version', 0) >= VERSION \
        and stances.enabled(w)


def _state(w):
    return w['procedure_versions']


# --- version chain (the audit layer) -------------------------------------------

def versions(w, g):
    """Every procedure version, from the audit chain. Immutable and
    complete, by construction of the stance chain."""
    chain = (g.get('stances') or {}).get('procedure')
    if not chain:
        return []
    out = []
    for record in chain['versions']:
        if record['action'] != 'adopt':
            continue
        out.append({'version': record['version'],
                    'period': record['period'],
                    'content': copy.deepcopy(record['content']),
                    'stamped_threshold':
                        record['procedure']['vote_threshold']})
    return out


def effective_procedure(w, g, period):
    """The procedure in force for a motion submitted at `period`:
    the latest version adopted in a strictly earlier period (a change
    takes effect from the next boundary), or the default."""
    in_force = None
    for row in versions(w, g):
        if row['period'] < period:
            in_force = row
    if in_force is None:
        return dict(DEFAULT_PROCEDURE)
    return {'vote_threshold': in_force['content']['vote_threshold'],
            'review_cooldown': in_force['content'].get('review_cooldown'),
            'source': f'version:{in_force["version"]}'}


def judge(w, g, motion_period, support_share):
    """Was a motion with this support, submitted in `motion_period`,
    adopted? Judged under the procedure in force at that period --
    for an amending motion, the old procedure. The comparison is
    strict (share > threshold), matching the conventional cfg
    judgment, so a tie at the threshold fails under both paths.
    Pure read: the same question about the same past round always
    gets the same answer, however the procedure has changed since
    (no retroactivity)."""
    procedure = effective_procedure(w, g, motion_period)
    return support_share > procedure['vote_threshold']


# --- world-internal archive (the losable layer) ----------------------------------

def sync_archive(w, g, rid):
    """Mirror the audit chain into the world archive, applying the
    capacity (oldest versions shed first, P4 semantics) when one is
    configured. Shed versions are recorded as losses."""
    if not enabled(w):
        return []
    state = _state(w)
    chain_versions = [row['version'] for row in versions(w, g)]
    mirror = state['archive_mirror'].setdefault(rid, [])
    for version in chain_versions:
        if version not in mirror:
            mirror.append(version)
    capacity = state['params'].get('archive_capacity')
    lost = []
    if capacity is not None:
        while len(mirror) > capacity:
            shed = mirror.pop(0)
            loss = {'institution': rid, 'version': shed,
                    'period': w['period'] + 1, 'kind': 'version.lost'}
            state['archive_losses'].append(loss)
            lost.append(loss)
    return lost


def validity_view(w, g, rid, version):
    """Two-layer view of one version: the audit layer always
    preserves it; the world layer reports 'confirmable' while its
    archive mirror holds the version and 'unconfirmable' after the
    mirror has lost it. Unconfirmability is a state, not an error."""
    in_audit = any(row['version'] == version for row in versions(w, g))
    mirror = _state(w)['archive_mirror'].get(rid, []) if enabled(w) else []
    return {'audit': 'preserved' if in_audit else 'absent',
            'world': 'confirmable' if version in mirror
                     else 'unconfirmable'}


def season_end(w, rng, log, api):
    if not enabled(w):
        return {}
    lost = []
    for rid in sorted(w.get('institutions', {})):
        lost += sync_archive(w, w['institutions'][rid], rid)
    return {'archive_losses': len(lost)}
