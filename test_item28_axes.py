"""Unit tests for the item-28 separation integrity axis
(tools/item28_axes.separation_integrity, external review 2026-12-20
finding 4): the counts are filtered by the declared window and the
declared pair of sites, which the all-period contact totals cannot
express.

Also covers the review package 5 remainder (E3/E4/E5): the
classification breakdown by site and period phase, journal-derived
axes reporting None (not zero) when the journal is missing, and the
journal coverage check gating those axes."""
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

BASE = Path(__file__).parent
sys.path.insert(0, str(BASE / 'tools'))
sys.path.insert(0, str(BASE))
import item28_axes as axes

def decl():
    return {'sites': ['A', 'B'], 'start': 21, 'end': 61}


def sites():
    return {'p1': 'A', 'p2': 'B', 'p3': 'C', 'org_b': 'B', 'org_c': 'C'}


def travel(period, origin, destination):
    return {'kind': 'travel', 'period': period,
            'origin': origin, 'destination': destination}


def exchange(period, mode, origin, peer):
    return {'kind': 'exchange', 'period': period, 'mode': mode,
            'origin': origin, 'peer': peer, 'actor': 'x'}


class SeparationIntegrity(unittest.TestCase):
    def test_no_declaration_reports_none(self):
        self.assertIsNone(axes.separation_integrity(None, [], [], {}))

    def test_travel_between_pair_counts_only_inside_window(self):
        events = [
            travel(20, 'A', 'B'),   # before the window
            travel(21, 'A', 'B'),   # inside (start is inclusive)
            travel(60, 'B', 'A'),   # inside (end is exclusive)
            travel(61, 'A', 'B'),   # at the end: outside
            travel(30, 'A', 'C'),   # inside but not the pair
            travel(30, 'A', 'A'),   # inside, same site
        ]
        out = axes.separation_integrity(decl(), events, [], sites())
        self.assertEqual(out['travel_between_pair_in_window'], 2)

    def test_mail_between_pair_uses_peer_site(self):
        events = [
            exchange(30, '郵便', 'A', 'org_b'),  # A -> org at B: pair
            exchange(30, '郵便', 'A', 'org_c'),  # A -> org at C: not pair
            exchange(30, '郵便', 'C', 'org_b'),  # actor outside the pair
            exchange(10, '郵便', 'A', 'org_b'),  # outside the window
        ]
        out = axes.separation_integrity(decl(), [], events, sites())
        self.assertEqual(out['mail_between_pair_in_window'], 1)
        self.assertEqual(out['mail_from_pair_site_in_window'], {'A': 2})

    def test_third_site_in_person_is_a_candidate_not_pair_contact(self):
        events = [
            # A-resident meets B-resident in person (at a third site):
            # a candidate, reported separately from the stop-rule counts.
            exchange(30, '面会', 'A', 'p2'),
            exchange(30, '面会', 'A', 'p3'),  # peer is a C resident
        ]
        out = axes.separation_integrity(decl(), [], events, sites())
        self.assertEqual(
            out['third_site_in_person_candidates_in_window'], 1)
        self.assertEqual(out['mail_between_pair_in_window'], 0)
        self.assertEqual(out['travel_between_pair_in_window'], 0)


def naming(period, field, value, by, target=None):
    return {'origin': 'institution', 'act': 'classification',
            'period': period, 'field': field, 'value': value,
            'by': by, 'target': target}


class ClassificationBreakdown(unittest.TestCase):
    def setUp(self):
        self.institutions = {
            'i_a': {'site': 'A'}, 'i_b': {'site': 'B'},
            'i_gone': {},
        }
        self.records = [
            naming(10, 'kind', 'guild', 'i_a'),
            naming(30, 'kind', 'guild', 'i_a'),
            naming(30, 'relation', 'recognizes', 'i_a', 'i_b'),
            naming(70, 'relation', 'recognizes', 'i_b', 'i_a'),
            naming(70, 'relation', 'recognizes', 'i_a', 'i_gone'),
            naming(70, 'kind', 'guild', 'i_missing'),
            naming(None, 'kind', 'guild', 'i_b'),
        ]

    def test_by_site_uses_acting_institutions_final_world_site(self):
        out = axes.classification_breakdown(
            self.records, self.institutions, decl())
        self.assertEqual(out['by_site']['A']['total'], 4)
        self.assertEqual(out['by_site']['B']['total'], 2)
        # 'i_missing' is absent from the final world: unknown site.
        self.assertEqual(out['by_site']['unknown']['total'], 1)
        self.assertEqual(
            out['by_site']['A']['recognizes_site'],
            {'cross_site': 1, 'unknown': 1})
        self.assertEqual(
            out['by_site']['B']['recognizes_site'],
            {'cross_site': 1})

    def test_by_period_phase_splits_around_the_window(self):
        out = axes.classification_breakdown(
            self.records, self.institutions, decl())
        phases = out['by_period_phase']
        self.assertEqual(phases['before_window']['total'], 1)
        self.assertEqual(phases['in_window']['total'], 2)
        self.assertEqual(phases['after_window']['total'], 3)
        self.assertEqual(phases['unknown_period']['total'], 1)
        # The section 3 question: cross_site 'recognizes' appearing
        # after recontact is read off the after_window bucket.
        self.assertEqual(
            phases['after_window']['recognizes_site'],
            {'cross_site': 1, 'unknown': 1})
        self.assertEqual(
            phases['in_window']['recognizes_site'],
            {'cross_site': 1})

    def test_no_declaration_puts_everything_in_one_phase(self):
        out = axes.classification_breakdown(
            self.records, self.institutions, None)
        self.assertEqual(
            out['by_period_phase']['no_separation_window']['total'],
            6)


def populate_journal(root, events):
    """A minimal real journal, built with event_journal.Capture
    the way test_event_archive does."""
    import event_journal
    api = SimpleNamespace(EVENT_SINK=None)
    w = {'event_seq': 0, 'events': [], 'period': 0}
    with event_journal.Capture(root, w, api) as journal:
        for event in events:
            w['event_seq'] += 1
            journal.add({'id': w['event_seq'], **event})
        journal.publish('s1', w)
    (root / 'LATEST').write_text('s1')
    return w


def stub_world(monkey, world):
    fake = types.ModuleType('run')
    fake.load = lambda root: (world, None)
    monkey['previous'] = sys.modules.get('run')
    sys.modules['run'] = fake


class JournalAxes(unittest.TestCase):
    def setUp(self):
        self._previous = {}
        self.world = {
            'period': 100,
            'institutions': {'i_a': {'site': 'A'},
                              'i_b': {'site': 'B'}},
            'econ_namings': [
                naming(30, 'relation', 'recognizes', 'i_a', 'i_b')],
            'actors': {},
            'separation_window': decl(),
        }
        stub_world(self._previous, self.world)

    def tearDown(self):
        if self._previous.get('previous') is None:
            sys.modules.pop('run', None)
        else:
            sys.modules['run'] = self._previous['previous']

    def test_missing_journal_reports_none_not_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            status = axes.journal_status(root)
            self.assertFalse(status['present'])
            self.assertIsNone(status['coverage_ok'])
            out = axes.compute_axes(root)
            # E4: no journal -> not computable, never contact = 0.
            self.assertIsNone(out['contact_events'])
            self.assertIsNone(out['separation_integrity'])
            self.assertIsNone(out['institution_merges'])
            self.assertFalse(out['event_journal']['present'])
            # The record-layer axes still compute.
            self.assertEqual(
                out['institution_classification']['total'], 1)
            self.assertEqual(
                out['institution_classification']
                ['by_period_phase']['in_window']['total'], 1)

    def test_verified_journal_yields_real_zero_inside_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            populate_journal(root, [
                {'period': 10, 'kind': 'travel',
                 'origin': 'A', 'destination': 'B'},
                {'period': 30, 'kind': 'exchange', 'mode': '面会',
                 'origin': 'A', 'peer': 'someone'},
            ])
            status = axes.journal_status(root)
            self.assertTrue(status['present'])
            self.assertTrue(status['coverage_ok'], status)
            out = axes.compute_axes(root)
            self.assertEqual(out['contact_events']['travel_total'], 1)
            # A verified journal: the in-window travel count is a
            # genuine zero (the only travel is before the window).
            self.assertEqual(
                out['separation_integrity']
                ['travel_between_pair_in_window'], 0)
            self.assertEqual(out['institution_merges'], 0)

    def test_broken_journal_fails_coverage_and_blanks_axes(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            populate_journal(root, [
                {'period': 10, 'kind': 'travel',
                 'origin': 'A', 'destination': 'B'},
                {'period': 11, 'kind': 'travel',
                 'origin': 'B', 'destination': 'A'},
            ])
            with sqlite3.connect(root / 'events.sqlite') as db:
                db.execute('DELETE FROM event_rows WHERE id=1')
            status = axes.journal_status(root)
            self.assertTrue(status['present'])
            self.assertFalse(status['coverage_ok'])
            self.assertTrue(status['errors'])
            out = axes.compute_axes(root)
            # E5: unverified journal -> axes are None, not the
            # partial counts the surviving rows would give.
            self.assertIsNone(out['contact_events'])
            self.assertIsNone(out['separation_integrity'])
            self.assertIsNone(out['institution_merges'])


if __name__ == '__main__':
    unittest.main()
