"""Item 28 preregistered observation axes (separation and recontact).

The axis definitions are fixed by the preregistration document
(docs/item28_preregistration_2026-12-19.md section 2, fixed into
the repository 2026-12-20; the original is
~/workspace/civchat/CivChat_項目28事前登録_2026-12-19.md) *before*
the item-28 runs exist, so that when the runs complete the
measurement runs mechanically:

    python tools/item28_axes.py --run <run dir> [--label SEP]

The script is observation-side only: it reads the final world and
the event journal of a finished run, consumes no RNG and changes
nothing. An axis whose data source does not exist in a condition
reports None ('not_computable') instead of substituting another
source (preregistration section 5).

Axes (preregistration section 2):
  institution_classification
      Classification acts recorded in the econ record layer with
      origin 'institution' (the wiring added by the naming /
      classification record unit, PR #101): founding kind
      assignments (field 'kind') and 'recognizes' relations
      (field 'relation'). For 'recognizes', whether actor and
      target institutions sit at the same site in the final world
      is annexed (same_site / cross_site / unknown). The same acts
      are also broken down by site and by period phase
      (by_site / by_period_phase, review package 5 E3): the site
      is the acting institution's site in the final world -- the
      preregistration section 2 definition, whose measurement
      constraint is recorded in the preregistration (see the E6
      note there); an act whose institution is absent from the
      final world falls under 'unknown'. Period phases are
      relative to the world's separation declaration
      (before_window / in_window / after_window); without a
      declaration every act is 'no_separation_window', and an act
      without a period is 'unknown_period'.
  all_naming_acts
      The whole econ_namings layer by origin and act, as context:
      the retro check on run100_sfoff found no in-world other-
      group descriptions at all, so the baseline expectation is
      that only the institution-origin acts above are new.
  contact_events
      Cross-site contact in the event journal, all periods: travel
      events by origin/destination pair, and exchange events split
      by mode (in person = same location, by mail = different
      location). This is the exposure measure (before the window,
      inside it, and after recontact, undifferentiated). All
      journal-derived axes (contact_events, separation_integrity,
      institution_merges) are None when the event journal is
      missing or fails the integrity check below (review package
      5 E4): a missing record is 'not computable', never a
      fabricated zero -- in a separation run, zero contact is the
      evidence that the intervention held, so it must not be
      produced by an absent journal.
  event_journal
      The journal integrity check (review package 5 E5): whether
      events.sqlite exists, and whether every segment in the
      LATEST lineage passes event_archive.check_coverage with
      full=True (block contents / hot-row counts verified, not
      just ranges). The check result rides along so a reader can
      see which axes were computable and why.
  separation_integrity
      The separation integrity check (external review 2026-12-20,
      finding 4: contact_events alone cannot check it, because it
      never reads the declaration). Reads the world's separation
      declaration and counts, inside the window only, the contact
      between the declared pair of sites: travel between the pair
      (exact: origin/destination and period are all recorded), and
      mail exchanges between the pair (the actor's site is the
      recorded origin; the peer's site is read from the final
      world -- mail peers are organizations, which are site-fixed
      in practice). The preregistration section 5 stop rule reads
      these two counts: either being non-zero means the separation
      did not hold. A third quantity, third-site in-person
      candidates (residents of the two sites meeting in person at
      a third site, which separation.blocks does not suppress
      because it judges the current location), is reported as
      candidates -- the peer's home site is again the final-world
      location -- and is *not* part of the stop rule: the
      intervention's definition covers direct pair contact, and
      the third-site route is measured, not assumed away.
      None when the world carries no declaration, and also None
      when the journal is missing or unverified (a window count of
      zero is only meaningful from a verified journal).
  institution_merges
      institution_merge / institution_merged events, the only
      inter-group events found by the retro check (66 in
      run100_sfoff, all 'overlap').
"""

import argparse
import json
import sqlite3
import statistics
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

EVENT_KINDS = ('travel', 'exchange', 'institution_merge',
               'institution_merged')


def _iter_events(root, kinds):
    """Yield event payloads (dicts) for the given kinds, in journal
    order, following the established reader pattern (cold segments
    via event_archive, hot segments via the events view)."""
    import event_archive
    import event_journal
    from event_codec import decode
    path = root / 'events.sqlite'
    if not path.is_file():
        return
    wanted = set(kinds)
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro',
                         uri=True) as db:
        rows, _base = event_journal.lineage(
            db, (root / 'LATEST').read_text().strip())
        for _parent, segment, _first, _last in rows:
            cold = {}
            for kind in wanted:
                archived = event_archive.rows(root, db, segment,
                                              kind=kind)
                if archived is not None:
                    cold[kind] = [json.loads(x[3]) for x in archived]
            if cold:
                for kind in wanted:
                    yield from cold.get(kind, [])
                continue
            marks = ','.join('?' for _ in wanted)
            query = ('SELECT payload FROM events WHERE segment=? '
                     f'AND kind IN ({marks}) ORDER BY id')
            for (payload,) in db.execute(
                    query, [segment, *sorted(wanted)]):
                yield json.loads(decode(payload))


def _distribution(values):
    if not values:
        return None
    return {'count': len(values), 'min': min(values),
            'median': statistics.median(values),
            'max': max(values),
            'mean': round(statistics.fmean(values), 6)}


def journal_status(root):
    """Journal presence and integrity (review package 5 E4/E5).

    Returns a plain dict: 'present' (events.sqlite exists),
    'coverage_ok' (True only when every lineage segment passes
    event_archive.check_coverage with full=True; False when a
    segment fails; None when there is no journal to check), the
    per-segment 'errors', and the lineage 'segments' count. Any
    exception while opening or walking the journal is a failed
    check, not a silent pass."""
    root = Path(root)
    path = root / 'events.sqlite'
    if not path.is_file():
        return {'present': False, 'coverage_ok': None,
                'segments': 0, 'errors': ['events.sqlite not found']}
    import event_archive
    import event_journal
    try:
        with sqlite3.connect(path.resolve().as_uri() + '?mode=ro',
                             uri=True) as db:
            rows, _base = event_journal.lineage(
                db, (root / 'LATEST').read_text().strip())
            errors = []
            for _parent, segment, first, last in rows:
                try:
                    event_archive.check_coverage(
                        root, db, segment, first, last, full=True)
                except Exception as exc:  # a failed segment is data
                    errors.append(f'{segment}: {exc}')
    except Exception as exc:  # unreadable journal: not computable
        return {'present': True, 'coverage_ok': False,
                'segments': 0, 'errors': [str(exc)]}
    return {'present': True, 'coverage_ok': not errors,
            'segments': len(rows), 'errors': errors}


def _recognizes_relation(record, institutions):
    """same_site / cross_site / unknown for a 'recognizes' record,
    or None for other records. Sites come from the final world
    (preregistration section 2; the E6 constraint)."""
    if not (record.get('field') == 'relation'
            and record.get('value') == 'recognizes'):
        return None
    a_site = institutions.get(record.get('by'), {}).get('site')
    t_site = institutions.get(record.get('target'), {}).get('site')
    if a_site is None or t_site is None:
        return 'unknown'
    return 'same_site' if a_site == t_site else 'cross_site'


def _period_phase(period, decl):
    """The period phase of an act relative to the separation
    declaration (review package 5 E3)."""
    if period is None:
        return 'unknown_period'
    if not decl:
        return 'no_separation_window'
    if period < decl['start']:
        return 'before_window'
    if period < decl['end']:
        return 'in_window'
    return 'after_window'


def classification_breakdown(records, institutions, decl):
    """Site and period-phase breakdowns of institution-origin
    classification acts (review package 5 E3). Pure: records are
    econ_namings dicts already filtered to origin 'institution';
    the site is the acting institution's ('by') site in the final
    world, 'unknown' when it is not there. Each bucket carries the
    same shape as the world-wide axis (total / by_field / by_value
    / periods / recognizes_site) so the preregistration section 3
    questions -- accumulation inside each site during the window,
    cross_site acts after recontact -- read off directly."""
    buckets = {'by_site': {}, 'by_period_phase': {}}

    def bucket(store, key):
        if key not in store:
            store[key] = {'total': 0, 'by_field': Counter(),
                          'by_value': Counter(), 'periods': [],
                          'recognizes_site': Counter()}
        return store[key]

    for record in records:
        site = institutions.get(
            record.get('by'), {}).get('site') or 'unknown'
        targets = (bucket(buckets['by_site'], site),
                   bucket(buckets['by_period_phase'],
                          _period_phase(record.get('period'), decl)))
        for entry in targets:
            entry['total'] += 1
            entry['by_field'][record.get('field')] += 1
            entry['by_value'][(record.get('field'),
                               record.get('value'))] += 1
            if record.get('period') is not None:
                entry['periods'].append(record['period'])
            relation = _recognizes_relation(record, institutions)
            if relation is not None:
                entry['recognizes_site'][relation] += 1

    def plain(store):
        return {key: {'total': entry['total'],
                      'by_field': dict(entry['by_field']),
                      'by_value': {f'{f}={v}': n for (f, v), n
                                   in sorted(entry['by_value']
                                             .items())},
                      'periods': _distribution(entry['periods']),
                      'recognizes_site':
                          dict(entry['recognizes_site'])}
                for key, entry in sorted(store.items())}

    return {'by_site': plain(buckets['by_site']),
            'by_period_phase': plain(buckets['by_period_phase'])}


def separation_integrity(decl, travel_events, exchange_events,
                         actor_sites):
    """The window-and-pair filtered integrity counts (see the module
    docstring). Pure: events are journal payloads (dicts with
    'period'), actor_sites maps actor id -> site from the final
    world. Returns None when there is no declaration."""
    if not decl:
        return None
    site_a, site_b = decl['sites']
    pair = {site_a, site_b}
    start, end = decl['start'], decl['end']

    def in_window(event):
        period = event.get('period')
        return period is not None and start <= period < end

    travel_between = sum(
        1 for e in travel_events
        if in_window(e)
        and {e.get('origin'), e.get('destination')} == pair)
    mail_from_pair = Counter()
    mail_between = 0
    third_site_candidates = 0
    for e in exchange_events:
        if not in_window(e):
            continue
        origin = e.get('origin')
        if origin not in pair:
            continue
        peer_site = actor_sites.get(e.get('peer'))
        if e.get('mode') == '郵便':
            mail_from_pair[origin] += 1
            if peer_site in pair and peer_site != origin:
                mail_between += 1
        elif e.get('mode') == '面会':
            if peer_site in pair and peer_site != origin:
                third_site_candidates += 1
    return {
        'sites': [site_a, site_b],
        'window': [start, end],
        'travel_between_pair_in_window': travel_between,
        'mail_between_pair_in_window': mail_between,
        'mail_from_pair_site_in_window': dict(mail_from_pair),
        'third_site_in_person_candidates_in_window':
            third_site_candidates,
    }


def compute_axes(root):
    root = Path(root)
    import run as run_module
    w, _plan = run_module.load(root)

    institutions = w.get('institutions', {})

    decl = w.get('separation_window')
    namings = w.get('econ_namings')
    if namings is None:
        institution_classification = None
        all_naming_acts = None
    else:
        by_origin_act = Counter()
        inst_periods = []
        by_field = Counter()
        by_value = Counter()
        recognizes_site = Counter()
        inst_records = []
        for record in namings:
            by_origin_act[(record.get('origin'),
                           record.get('act'))] += 1
            if record.get('origin') != 'institution':
                continue
            inst_records.append(record)
            inst_periods.append(record.get('period'))
            by_field[record.get('field')] += 1
            by_value[(record.get('field'),
                      record.get('value'))] += 1
            relation = _recognizes_relation(record, institutions)
            if relation is not None:
                recognizes_site[relation] += 1
        breakdown = classification_breakdown(
            inst_records, institutions, decl)
        institution_classification = {
            'total': sum(by_field.values()),
            'by_field': dict(by_field),
            'by_value': {f'{f}={v}': n
                         for (f, v), n in sorted(by_value.items())},
            'periods': _distribution(
                [p for p in inst_periods if p is not None]),
            'recognizes_site': dict(recognizes_site),
            'by_site': breakdown['by_site'],
            'by_period_phase': breakdown['by_period_phase'],
        }
        all_naming_acts = {
            'total': len(namings),
            'by_origin_act': {f'{o}/{a}': n for (o, a), n
                              in sorted(by_origin_act.items())},
        }

    journal = journal_status(root)
    if journal['present'] and journal['coverage_ok']:
        travel_pairs = Counter()
        exchange_modes = Counter()
        travel_events = []
        exchange_events = []
        merges = 0
        for event in _iter_events(root, EVENT_KINDS):
            kind = event.get('kind')
            if kind == 'travel':
                travel_pairs[(event.get('origin'),
                              event.get('destination'))] += 1
                travel_events.append(event)
            elif kind == 'exchange':
                exchange_modes[event.get('mode')] += 1
                exchange_events.append(event)
            elif kind in ('institution_merge',
                          'institution_merged'):
                merges += 1
        contact_events = {
            'travel_total': sum(travel_pairs.values()),
            'travel_pairs': {f'{a}->{b}': n for (a, b), n
                             in sorted(travel_pairs.items())},
            'exchange_by_mode': dict(exchange_modes),
        }
        actor_sites = {k: a.get('location')
                       for k, a in w.get('actors', {}).items()}
        integrity = separation_integrity(
            decl, travel_events, exchange_events, actor_sites)
    else:
        # E4: no verified journal, no journal-derived numbers --
        # None ('not computable'), never a fabricated zero.
        contact_events = None
        integrity = None
        merges = None

    return {
        'period': w.get('period'),
        'institution_classification': institution_classification,
        'all_naming_acts': all_naming_acts,
        'contact_events': contact_events,
        'separation_integrity': integrity,
        'institution_merges': merges,
        'event_journal': journal,
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    parser.add_argument('--label', default=None)
    parser.add_argument('--out', default=None)
    args = parser.parse_args(argv)
    axes = compute_axes(args.run)
    if args.label:
        axes = {'label': args.label, **axes}
    text = json.dumps(axes, ensure_ascii=False, indent=2,
                      sort_keys=True)
    if args.out:
        Path(args.out).write_text(text + '\n')
    print(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
