"""Domain-generic learning foundation (stage 0).

Beliefs are held per holder as decayed sufficient statistics plus explicit
hypotheses drawn from a lattice.  Everything domain-specific -- the
hypothesis lattice, what counts as an outcome, and the observation scope --
is supplied by an adapter dict; this module carries no domain knowledge of
its own and never imports engine (rng and log callables are passed in).

World state stays plain dict/list/float, scans are in sorted order, and
stored statistics are rounded to 12 decimal places.
"""

import math

import residuals


DEFAULTS = {
    'sigma': 0.15,
    'penalty': 0.5,
    'half_life': 12.0,
    'surprise_decay': 0.7,
    'theta_review': 1.0,
    'n_min': 4.0,
    'theta_cand': math.log(3),
    'theta_adopt': math.log(10),
    'm_hits': 2,
    'tau_hit': 0.1,
    'dormant_after': 3,
}

REF_KINDS = ('evidence', 'caused_by', 'precedent', 'belief')

RECENT_REFS_MAX = 32


def _round(value):
    return round(value, 12)


# --- flag (sf_mode.configure shape) -------------------------------------

def enabled(w):
    return w.get('learning_enabled') is True


def configure(w, enabled=False):
    if type(enabled) is not bool:
        raise ValueError('learning_enabled must be a bool')
    w['learning_enabled'] = enabled


# --- learning-only RNG substream -----------------------------------------

def stream_key(holder_id, season, purpose):
    return f'learning:{holder_id}:{season}:{purpose}'


def conservatism(w, rng, holder_id):
    """Deterministic per-holder conservatism in [0, 2), from its own stream."""
    value = _round(rng(w, f'learning:conservatism:{holder_id}').random() * 2.0)
    return value if value < 2.0 else 1.999999999999


# --- refs (the stage-0 minimum of the shared reference layer) ------------

def make_ref(event_id, kind):
    if kind not in REF_KINDS:
        raise ValueError(f'unknown ref kind: {kind!r}')
    return {'id': event_id, 'kind': kind}


def make_experience_ref(event_id, season, access, weight):
    return {'source_event_id': event_id, 'season': season,
            'access': access, 'weight': weight}


def check_experience_ref(ref, intake_season):
    """Invariant: a holder cannot learn from an event dated after intake."""
    if ref['season'] > intake_season:
        raise ValueError('experience ref is from a later season than intake')
    return ref


# --- belief store (world layer) ------------------------------------------

def dkey(domain_key):
    if isinstance(domain_key, str):
        return domain_key
    return '|'.join(str(part) for part in domain_key)


def get_store(w, holder_id, holder_kind, rng):
    if not enabled(w):
        raise ValueError('learning is not enabled in this world')
    stores = w.setdefault('beliefs', {})
    store = stores.get(holder_id)
    if store is None:
        store = {
            'holder_id': holder_id,
            'holder_kind': holder_kind,
            'conservatism': conservatism(w, rng, holder_id),
            'calib': {},
            'hypotheses': {},
            'active': {},
            'surprise': {},
            'surprise_season': {},
            'teaching': {},
            'hyp_seq': 0,
        }
        stores[holder_id] = store
    return store


# --- adapter parameters ----------------------------------------------------

def _params(adapter):
    params = dict(DEFAULTS)
    for name in DEFAULTS:
        if name in adapter:
            params[name] = adapter[name]
    params['origin'] = adapter.get('origin', 'own_review')
    return params


def _form_of(adapter, name):
    for entry_name, a, b in adapter['lattice']:
        if entry_name == name:
            return (a, b)
    raise ValueError(f'baseline form not in lattice: {name!r}')


def predict(form, o):
    a, b = form
    return a + b * o


def _active_form(store, adapter, key):
    hyp_id = store['active'].get(key)
    if hyp_id is not None:
        hyp = store['hypotheses'][hyp_id]
        return (hyp['form'][0], hyp['form'][1])
    return _form_of(adapter, adapter['baseline'])


# --- decayed sufficient statistics -----------------------------------------

def new_stats(season):
    return {'w': 0.0, 's_o': 0.0, 's_r': 0.0, 's_oo': 0.0, 's_or': 0.0,
            's_rr': 0.0, 'last_season': season, 'recent_refs': []}


def _decay_factor(stats, season, half_life):
    dt = season - stats['last_season']
    if dt <= 0:
        return 1.0, dt
    return 2.0 ** (-dt / half_life), dt


def stats_add(stats, o, r, weight, season, half_life, event_id=None):
    gamma, dt = _decay_factor(stats, season, half_life)
    if gamma != 1.0:
        for field in ('w', 's_o', 's_r', 's_oo', 's_or', 's_rr'):
            stats[field] = _round(stats[field] * gamma)
    stats['w'] = _round(stats['w'] + weight)
    stats['s_o'] = _round(stats['s_o'] + weight * o)
    stats['s_r'] = _round(stats['s_r'] + weight * r)
    stats['s_oo'] = _round(stats['s_oo'] + weight * o * o)
    stats['s_or'] = _round(stats['s_or'] + weight * o * r)
    stats['s_rr'] = _round(stats['s_rr'] + weight * r * r)
    if dt > 0:
        stats['last_season'] = season
    if event_id is not None:
        refs = stats['recent_refs']
        refs.append(event_id)
        del refs[:-RECENT_REFS_MAX]
    return stats


def stats_sse(stats, a, b):
    return _round(stats['s_rr'] - 2 * a * stats['s_r'] - 2 * b * stats['s_or']
                  + a * a * stats['w'] + 2 * a * b * stats['s_o']
                  + b * b * stats['s_oo'])


# --- outcome intake ----------------------------------------------------------

def note_outcome(w, store, adapter, o, r, season, event_id=None, weight=1.0):
    params = _params(adapter)
    key = dkey(adapter['domain_key'])
    stats = store['calib'].get(key)
    if stats is None:
        stats = store['calib'][key] = new_stats(season)
    active_form = _active_form(store, adapter, key)
    active_err = abs(r - predict(active_form, o))
    # Prospective scoring for candidates: predictions are scored against the
    # outcome as it arrives, before any review in this season can adopt.
    for hyp_id in sorted(store['hypotheses']):
        hyp = store['hypotheses'][hyp_id]
        if hyp['status'] != 'candidate' or hyp['domain_key'] != key:
            continue
        hyp['prospective_trials'] += 1
        cand_err = abs(r - predict(hyp['form'], o))
        if cand_err < params['tau_hit'] and cand_err < active_err:
            hyp['prospective_hits'] += 1
            hyp['last_hit_season'] = season
    stats_add(stats, o, r, weight, season, params['half_life'],
              event_id=event_id)
    surprise = store['surprise'].get(key, 0.0)
    prev_season = store['surprise_season'].get(key)
    if prev_season is not None and season > prev_season:
        surprise *= params['surprise_decay'] ** (season - prev_season)
    surprise = _round(surprise + weight * active_err)
    store['surprise'][key] = surprise
    store['surprise_season'][key] = season
    return surprise


# --- review procedure ---------------------------------------------------------

def _log_likelihood(stats, form, baseline_form, params):
    sse_base = stats_sse(stats, baseline_form[0], baseline_form[1])
    sse = stats_sse(stats, form[0], form[1])
    return _round((sse_base - sse) / (2 * params['sigma'] ** 2)
                  - params['penalty'])


def review_domain(w, store, adapter, season, log):
    """Run one review pass for a domain; returns the transitions that occurred.

    Stage 0 stops at recording evidence_refs on the adoption event; past
    trials are not reclassified here.
    """
    params = _params(adapter)
    key = dkey(adapter['domain_key'])
    holder_id = store['holder_id']
    transitions = []

    # Dormancy does not wait for surprise: a candidate that never predicts
    # prospectively within dormant_after seasons of its last hit (or of its
    # creation) is retired to the residuals.
    for hyp_id in sorted(store['hypotheses']):
        hyp = store['hypotheses'][hyp_id]
        if hyp['status'] != 'candidate' or hyp['domain_key'] != key:
            continue
        reference = hyp['last_hit_season']
        if reference is None:
            reference = hyp['created_season']
        if season - reference >= params['dormant_after']:
            hyp['status'] = 'dormant'
            hyp['dormant_season'] = season
            residuals.append(
                w, site='learning', kind='hypothesis', ref=hyp_id,
                reason='dormant',
                payload={'holder_id': holder_id, 'domain_key': key,
                         'form': list(hyp['form']), 'season': season})
            transitions.append({'kind': 'dormant', 'hyp_id': hyp_id})

    stats = store['calib'].get(key)
    if stats is None:
        return transitions
    if stats['w'] < params['n_min']:
        return transitions
    if store['surprise'].get(key, 0.0) <= params['theta_review']:
        return transitions

    baseline_form = _form_of(adapter, adapter['baseline'])
    active_id = store['active'].get(key)
    if active_id is not None:
        active_hyp = store['hypotheses'][active_id]
        active_form = (active_hyp['form'][0], active_hyp['form'][1])
    else:
        active_form = baseline_form
    l_active = _log_likelihood(stats, active_form, baseline_form, params)
    scores = {}
    for name, a, b in adapter['lattice']:
        scores[name] = _log_likelihood(stats, (a, b), baseline_form, params)

    # Candidate creation, in lattice order.
    held_forms = {
        tuple(store['hypotheses'][hyp_id]['form'])
        for hyp_id in sorted(store['hypotheses'])
        if store['hypotheses'][hyp_id]['domain_key'] == key
        and store['hypotheses'][hyp_id]['status'] in ('candidate', 'held')
    }
    for name, a, b in adapter['lattice']:
        if (a, b) == active_form or (a, b) in held_forms:
            continue
        if scores[name] - l_active < params['theta_cand']:
            continue
        store['hyp_seq'] += 1
        hyp_id = f'hyp:{holder_id}:{season}:{store["hyp_seq"]}'
        store['hypotheses'][hyp_id] = {
            'hyp_id': hyp_id,
            'holder_id': holder_id,
            'domain_key': key,
            'form': [a, b],
            'status': 'candidate',
            'log_evidence': _round(scores[name] - l_active),
            'prospective_hits': 0,
            'prospective_trials': 0,
            'origin': params['origin'],
            'evidence_refs': list(stats['recent_refs']),
            'created_season': season,
            'adopted_season': None,
            'abandoned_season': None,
            'last_hit_season': None,
        }
        held_forms.add((a, b))
        transitions.append({'kind': 'candidate_created', 'hyp_id': hyp_id,
                            'form': [a, b]})

    # Adoption: the first candidate (sorted hyp_id order) that clears the
    # adoption threshold and has enough prospective hits replaces the active
    # hypothesis.
    for hyp_id in sorted(store['hypotheses']):
        hyp = store['hypotheses'][hyp_id]
        if hyp['status'] != 'candidate' or hyp['domain_key'] != key:
            continue
        score = _log_likelihood(stats, hyp['form'], baseline_form, params)
        if score - l_active < params['theta_adopt'] + store['conservatism']:
            continue
        if hyp['prospective_hits'] < params['m_hits']:
            continue
        old_id = store['active'].get(key)
        hyp['status'] = 'held'
        hyp['adopted_season'] = season
        store['active'][key] = hyp_id
        refs = [make_ref(event_id, 'evidence')
                for event_id in hyp['evidence_refs']]
        if old_id is not None:
            refs.append(make_ref(old_id, 'belief'))
        log(w, 'belief.hypothesis_adopted', actor=holder_id, hyp=hyp_id,
            form=list(hyp['form']), refs=refs)
        transitions.append({'kind': 'adopted', 'hyp_id': hyp_id,
                            'form': list(hyp['form'])})
        if old_id is not None:
            old = store['hypotheses'][old_id]
            old['status'] = 'abandoned'
            old['abandoned_season'] = season
            residuals.append(
                w, site='learning', kind='hypothesis', ref=old_id,
                reason='superseded',
                payload={'holder_id': holder_id, 'domain_key': key,
                         'form': list(old['form']), 'season': season,
                         'superseded_by': hyp_id})
            transitions.append({'kind': 'superseded', 'hyp_id': old_id,
                                'by': hyp_id})
        break
    return transitions


# --- teaching statistics (container for the stage-2 adapter) -----------------

def new_teaching_stats(season):
    return {'alpha': 1.0, 'beta': 1.0, 'last_season': season,
            'recent_refs': []}


def teaching_add(store, key, success, season, half_life, event_id=None,
                 bonus=0.0):
    tkey = dkey(key)
    stats = store['teaching'].get(tkey)
    if stats is None:
        stats = store['teaching'][tkey] = new_teaching_stats(season)
    dt = season - stats['last_season']
    if dt > 0:
        gamma = 2.0 ** (-dt / half_life)
        stats['alpha'] = _round(1.0 + gamma * (stats['alpha'] - 1.0))
        stats['beta'] = _round(1.0 + gamma * (stats['beta'] - 1.0))
        stats['last_season'] = season
    stats['alpha'] = _round(stats['alpha'] + (1.0 if success else 0.0) + bonus)
    stats['beta'] = _round(stats['beta'] + (0.0 if success else 1.0))
    if event_id is not None:
        refs = stats['recent_refs']
        refs.append(event_id)
        del refs[:-RECENT_REFS_MAX]
    return stats


def teaching_mean_sd(stats):
    alpha, beta = stats['alpha'], stats['beta']
    total = alpha + beta
    mean = alpha / total
    sd = math.sqrt(alpha * beta / (total * total * (total + 1.0)))
    return (_round(mean), _round(sd))


# --- value history (recording only; simulation code never reads it) ----------

def record_values(w, season):
    history = w.setdefault('belief_history', {})
    season_row = history.setdefault(str(season), {})
    for holder_id in sorted(w.get('beliefs', {})):
        store = w['beliefs'][holder_id]
        keys = sorted(set(store['calib']) | set(store['active'])
                      | set(store['surprise']))
        row = {}
        for key in keys:
            form = None
            hyp_id = store['active'].get(key)
            if hyp_id is not None:
                form = list(store['hypotheses'][hyp_id]['form'])
            stats = store['calib'].get(key)
            row[key] = {
                'form': form,
                'w': stats['w'] if stats is not None else 0.0,
                'surprise': store['surprise'].get(key, 0.0),
            }
        season_row[holder_id] = row
    return history
