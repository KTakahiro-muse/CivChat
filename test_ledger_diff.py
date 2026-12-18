"""Tests for the ledger diff detection (T2, plan section 1.9).

The detection must (a) stay silent on the current code base, whose
constants are all either in the committed inventory or anchored in
the assumptions ledger, and (b) fire on a newly added constant, which
is the acceptance shape of T2 (an intentionally added constant shows
up as a diff).  Synthetic sources are used for (b) so the real tree is
never modified by the test.
"""
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / "tools"))

import ledger_diff


class LedgerDiff(unittest.TestCase):
    def test_current_tree_has_no_uncovered_constants(self):
        self.assertEqual(ledger_diff.uncovered(), {})

    def test_new_constant_in_source_is_detected(self):
        source = "EXISTING_LIMIT = 3\nBRAND_NEW_ASSUMPTION = 0.25\n"
        found = ledger_diff.scan_source(source)
        self.assertIn("BRAND_NEW_ASSUMPTION", found)
        known = ledger_diff.load_inventory() | ledger_diff.ledger_symbols()
        new = {name for name in found if name not in known}
        self.assertIn("BRAND_NEW_ASSUMPTION", new)

    def test_non_literal_and_lowercase_are_ignored(self):
        source = "computed = build()\nDYNAMIC = compute_default()\nlower = 1\n"
        self.assertEqual(ledger_diff.scan_source(source), {})

    def test_fixed_enumeration_is_detected(self):
        source = "STAGES = ('alpha', 'beta', 'gamma')\n"
        self.assertIn("STAGES", ledger_diff.scan_source(source))

    def test_current_tree_has_no_uncovered_expressions(self):
        self.assertEqual(ledger_diff.uncovered_expressions(), {})

    def test_expression_numbers_are_detected(self):
        # Audit problem 2: numbers inside an expression in a function
        # body are premises too; the scan keys them by the assignment
        # target's name.
        source = ("def f(u):\n"
                  "    base_accept = clamp(.35 + .45 * u['trust'])\n"
                  "    return base_accept\n")
        found = ledger_diff.scan_expression_numbers(source)
        self.assertEqual(found['base_accept']['numbers'], [0.35, 0.45])
        # ...while the constant scan stays silent on them.
        self.assertEqual(ledger_diff.scan_source(source), {})

    def test_pure_literals_stay_with_the_constant_scan(self):
        source = "LIMIT = 3\nscaled = LIMIT * 2\nplain = compute()\n"
        found = ledger_diff.scan_expression_numbers(source)
        self.assertNotIn('LIMIT', found)
        self.assertEqual(found['scaled']['numbers'], [2])
        self.assertNotIn('plain', found)


if __name__ == "__main__":
    unittest.main()
