"""Invariant tests for the Full test gate shard planner.

plan_shards.py generates the CI shard assignment from the test
modules on disk (it replaced the hand-written shard lists in the
workflow). These tests pin the invariant the gate relies on: every
discovered module is covered exactly once across the shards, the
plan is deterministic, and each pinned heavyweight test case of
test_run_preparation sits alone in its shard.
"""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / ".github" / "scripts" / "plan_shards.py"


def load_planner():
    spec = importlib.util.spec_from_file_location("plan_shards", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def module_of(unit, known_modules):
    if unit in known_modules:
        return unit
    for module in sorted(known_modules, key=len, reverse=True):
        if unit.startswith(module + "."):
            return module
    return None


class ShardPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.planner = load_planner()
        cls.modules = cls.planner.discover_modules()
        cls.shards = cls.planner.plan()

    def test_every_module_covered_exactly_once(self):
        seen = {}
        for units in self.shards:
            for unit in units:
                module = module_of(unit, self.modules)
                self.assertIsNotNone(module, f"unknown unit {unit}")
                if unit in self.modules:
                    # A whole-module unit must appear only once.
                    self.assertNotIn(unit, seen, f"duplicate unit {unit}")
                seen.setdefault(module, []).append(unit)
        self.assertEqual(set(seen), set(self.modules))

    def test_split_module_cases_partitioned(self):
        planner = self.planner
        if planner.SPLIT_MODULE not in self.modules:
            self.skipTest("split module not present")
        expected = set(planner.enumerate_cases(planner.SPLIT_MODULE))
        actual = {
            unit
            for units in self.shards
            for unit in units
            if unit.startswith(planner.SPLIT_MODULE + ".")
        }
        self.assertEqual(actual, expected)

    def test_plan_is_deterministic(self):
        self.assertEqual(self.planner.plan(), self.shards)

    def test_heavy_cases_sit_alone(self):
        flat = [unit for units in self.shards for unit in units]
        for case in self.planner.HEAVY_CASES:
            if case in flat:
                shard = next(u for u in self.shards if case in u)
                self.assertEqual(shard, [case])


if __name__ == "__main__":
    unittest.main()
