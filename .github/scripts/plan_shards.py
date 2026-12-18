#!/usr/bin/env python3
"""Plan the Full test gate shards from the test modules on disk.

This replaces the hand-written shard lists that used to live in
.github/workflows/full-test-gate.yml. Those lists were the most
frequently conflicting file in the repository: every unit that added
a test module had to append to the same lines, so open PRs collided
with each other and with later merges even when their code did not
overlap at all. The workflow now runs this script in a plan job and
feeds the generated matrix to the shard jobs, so adding or removing
a test module never requires a workflow edit.

Assignment rules (all deterministic, derived from the files on
disk):

- Module discovery is the same rule as run_full_tests.py and
  check_gate.py: every root test_*.py module plus
  physics.test_engine. check_gate.py still verifies coverage from
  the files on disk, so a planning bug cannot silently drop a
  module from the gate.
- test_run_preparation is split by test case, as before: the module
  is dominated by subprocess run.py preparations, so its cases are
  enumerated from the source (ast, no import) and dealt separately.
  The two heavyweight cases in HEAVY_CASES each get a shard of
  their own; the remaining cases of the module ride together at
  the head of the first shared shard. If a named heavyweight case
  no longer exists it simply drops out of the pinning; every case
  is still covered exactly once.
- Every other module is one unit. Units are dealt round-robin over
  the shared shards in sorted order, so the shard sizes stay within
  one unit of each other.

Usage: plan_shards.py [--shards N]
Prints the GitHub Actions matrix JSON ({"include": [...]}) on
stdout. The default shard count is 6, as in the hand-written lists.
This script is part of the gate tooling; it is not part of the test
suite itself (its coverage invariant is exercised by
test_shard_plan.py).
"""

import argparse
import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SPLIT_MODULE = "test_run_preparation"
HEAVY_CASES = [
    "test_run_preparation.RunPreparation.test_new_world_defaults_and_legacy_run",
    "test_run_preparation.RunPreparation.test_experimental_flags_persist_and_zero_contagion_removes_config",
]


def discover_modules():
    mods = sorted(p.stem for p in ROOT.glob("test_*.py"))
    if (ROOT / "physics" / "test_engine.py").exists():
        mods.append("physics.test_engine")
    return mods


def enumerate_cases(module):
    """All dotted test ids of a root module, read from the source
    with ast so planning never imports the module under test."""
    path = ROOT / f"{module}.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    cases = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name.startswith(
                    "test_"
                ):
                    cases.append(f"{module}.{node.name}.{item.name}")
    return sorted(cases)


def plan(shard_count=6):
    """Return the shards as a list of unit lists (unit = module name
    or dotted test id), in shard order."""
    modules = discover_modules()
    shards = [[] for _ in range(shard_count)]
    shared_start = 0
    rest = []
    for module in modules:
        if module == SPLIT_MODULE:
            cases = enumerate_cases(module)
            heavy = [c for c in HEAVY_CASES if c in cases]
            light = [c for c in cases if c not in HEAVY_CASES]
            for case in heavy:
                if shared_start >= shard_count:
                    break
                shards[shared_start] = [case]
                shared_start += 1
            if light:
                # The light cases of the split module ride together
                # as one group at the head of the shared shards.
                rest.append(light)
        else:
            rest.append([module])
    shared = list(range(shared_start, shard_count))
    if not shared:
        raise SystemExit("shard count too small for the pinned heavy cases")
    for i, group in enumerate(rest):
        shards[shared[i % len(shared)]].extend(group)
    return shards


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shards", type=int, default=6)
    args = parser.parse_args()
    shards = plan(args.shards)
    include = [
        {"shard": i + 1, "modules": " ".join(units)}
        for i, units in enumerate(shards)
    ]
    json.dump({"include": include}, sys.stdout)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
