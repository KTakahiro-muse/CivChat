"""Unit tests for the item-28 separation integrity axis
(tools/item28_axes.separation_integrity, external review 2026-12-20
finding 4): the counts are filtered by the declared window and the
declared pair of sites, which the all-period contact totals cannot
express."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'tools'))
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


if __name__ == '__main__':
    unittest.main()
