#!/usr/bin/env python3
"""Gate check: verify the merged ci-results.json is self-consistent
and covers every test module, without any hand-held baseline.

This replaces the former baseline guard (compare_gate.py), which
compared totals and skip counts against numbers recorded by hand;
every test addition or removal then needed a matching baseline
update in the same change. There is no baseline anymore. What this
check verifies instead, all derived from the run itself and from
the files on disk:

1. No module failed.
2. Module coverage: the set of modules in the results equals the
   set of test modules present in the checkout (root test_*.py plus
   physics.test_engine, the same discovery rule as
   run_full_tests.py). A module missing from every shard list in
   the workflow is caught here rather than silently skipped; a
   result module with no file is caught too.
3. Self-consistency: for every module, collected (test cases the
   loader finds, counted independently of the run) equals
   executed + skipped, where executed = ran - skipped. The merged
   totals must likewise equal the sums over the module entries.

Adding or removing tests or modules never requires updating this
script; when a module is added or removed, update the shard lists
in .github/workflows/full-test-gate.yml in the same change.

Usage: check_gate.py [results.json]
Defaults to ci-results.json at the repository root. Prints one line
per problem found and exits 1 if any check fails.
This script is part of the gate tooling; it is not part of the test
suite itself.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def discover_modules():
    mods = sorted(p.stem for p in ROOT.glob("test_*.py"))
    if (ROOT / "physics" / "test_engine.py").exists():
        mods.append("physics.test_engine")
    return mods


def main():
    results_path = (
        Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "ci-results.json"
    )
    data = json.loads(results_path.read_text(encoding="utf-8"))
    problems = []

    failed = data.get("failed_modules") or []
    if failed:
        problems.append(f"failed modules: {failed}")

    by_module = {}
    for entry in data["modules"]:
        module = entry["module"]
        if module in by_module:
            problems.append(f"{module}: duplicate module entry in results")
        by_module.setdefault(module, []).append(entry)

    expected = set(discover_modules())
    actual = set(by_module)
    for module in sorted(expected - actual):
        problems.append(
            f"{module}: test module exists on disk but is missing "
            "from the results (not covered by any shard?)"
        )
    for module in sorted(actual - expected):
        problems.append(
            f"{module}: present in the results but no such test "
            "module on disk"
        )

    totals = {"collected": 0, "ran": 0, "skipped": 0}
    collected_known = True
    for module in sorted(actual & expected):
        entries = by_module[module]
        collected_values = [e.get("collected", -1) for e in entries]
        ran = sum(e["ran"] for e in entries)
        skipped = sum(e["skipped"] for e in entries)
        executed = ran - skipped
        if any(v < 0 for v in collected_values):
            problems.append(
                f"{module}: collected count unavailable "
                "(a shard result predates collected recording?)"
            )
            collected_known = False
        else:
            collected = sum(collected_values)
            if collected != executed + skipped:
                problems.append(
                    f"{module}: not self-consistent: "
                    f"collected={collected} but executed={executed} "
                    f"+ skipped={skipped}"
                )
            totals["collected"] += collected
        totals["ran"] += ran
        totals["skipped"] += skipped

    if data.get("module_count") != len(data["modules"]):
        problems.append(
            f"module_count={data.get('module_count')} but "
            f"{len(data['modules'])} module entries"
        )
    for key, total_key in (
        ("collected", "total_collected"),
        ("ran", "total_ran"),
        ("skipped", "total_skipped"),
    ):
        if key == "collected" and not collected_known:
            continue
        if data.get(total_key) is not None and data[total_key] != totals[key]:
            problems.append(
                f"{total_key}={data[total_key]} but module entries "
                f"sum to {totals[key]}"
            )

    if problems:
        for problem in problems:
            print(f"PROBLEM: {problem}")
        print(f"GATE CHECK: FAILED ({len(problems)} problem(s))")
        return 1
    print(
        f"GATE CHECK: OK (modules={len(actual)} "
        f"collected={totals['collected']} ran={totals['ran']} "
        f"skipped={totals['skipped']}, no failed modules, "
        "coverage and self-consistency hold)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
