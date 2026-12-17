"""Static checks for the assumptions ledger (T1, plan section 1.9).

The ledger (docs/assumptions_ledger.json) records the world's implicit
assumptions with symbol anchors instead of line numbers. This test only
reads files: it verifies the ledger's shape and that every anchored
symbol still exists as a string in its target file, so the ledger
cannot silently rot when code moves. It never runs the world.
"""
import json
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
LEDGER = BASE / "docs" / "assumptions_ledger.json"

CATEGORIES = {"自然法則", "主体モデル", "社会状態", "実行系", "世界外との境界", "特権主体"}
MUTABILITY = {"W", "E", "C"}
REQUIRED = ("id", "statement", "category", "mutability", "anchors")


def load():
    return json.loads(LEDGER.read_text(encoding="utf-8"))


class AssumptionsLedger(unittest.TestCase):
    def test_at_least_29_entries_with_unique_ids(self):
        entries = load()["entries"]
        self.assertGreaterEqual(len(entries), 29)
        ids = [e["id"] for e in entries]
        self.assertEqual(len(ids), len(set(ids)))

    def test_required_fields_categories_and_mutability(self):
        for e in load()["entries"]:
            for field in REQUIRED:
                self.assertIn(field, e, f"entry {e.get('id')}: missing {field}")
            self.assertIsInstance(e["statement"], str)
            self.assertTrue(e["statement"])
            self.assertIn(e["category"], CATEGORIES, f"entry {e['id']}")
            self.assertIsInstance(e["mutability"], list)
            self.assertTrue(e["mutability"], f"entry {e['id']}")
            self.assertLessEqual(set(e["mutability"]), MUTABILITY, f"entry {e['id']}")
            self.assertIsInstance(e["anchors"], list)
            self.assertTrue(e["anchors"], f"entry {e['id']}")
            for anchor in e["anchors"]:
                self.assertIn("file", anchor)
                self.assertIn("symbol", anchor)

    def test_every_anchor_symbol_exists_in_its_file(self):
        for e in load()["entries"]:
            for anchor in e["anchors"]:
                path = BASE / anchor["file"]
                self.assertTrue(path.is_file(), f"entry {e['id']}: no file {anchor['file']}")
                text = path.read_text(encoding="utf-8", errors="ignore")
                self.assertIn(
                    anchor["symbol"], text,
                    f"entry {e['id']}: symbol {anchor['symbol']!r} not found in {anchor['file']}",
                )


if __name__ == "__main__":
    unittest.main()
