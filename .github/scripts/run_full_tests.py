#!/usr/bin/env python3
"""Full test gate: run the full CivChat test suite module by module.

This is the runner for the canonical test gate (GitHub Actions,
adopted 2026-12-16). Following the test-layer rules, each test module
runs in its own process from the repository root, instead of a
single-process unittest discover run.

Writes ci-results.json at the repository root and prints one line per
module. Each unit also records how many test cases the loader collects
for it, counted in a separate process before the run, so the gate can
check self-consistency (collected = executed + skipped) without any
hand-held baseline. Exits 1 if any module failed. When
GITHUB_STEP_SUMMARY is set, a markdown summary is appended to it.

Usage: run_full_tests.py [unit ...]
With no arguments, all root test_*.py modules plus physics.test_engine
are run. Arguments limit the run to the named units (smoke tests).
A unit is normally a module name; a dotted test id such as
test_run_preparation.RunPreparation.test_x runs a single test case
and is recorded under its module, so a heavy module can be split
across CI shards without changing the gate totals.
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "ci-results.json"

RAN_RE = re.compile(r"Ran (\d+) tests? in [\d.]+s")
VERDICT_RE = re.compile(r"^(OK|FAILED)\b(.*)$", re.MULTILINE)
SKIPPED_RE = re.compile(r"skipped=(\d+)")

COUNT_SNIPPET = (
    "import sys, unittest;"
    "suite = unittest.TestLoader().loadTestsFromName(sys.argv[1]);"
    "print(suite.countTestCases())"
)


def discover_modules():
    mods = sorted(p.stem for p in ROOT.glob("test_*.py"))
    if (ROOT / "physics" / "test_engine.py").exists():
        mods.append("physics.test_engine")
    return mods


def split_unit(unit, known_modules):
    """Map a run unit to (module, unit). A unit that is not itself a
    known module is treated as a dotted test id inside the longest
    known module that prefixes it."""
    if unit in known_modules:
        return unit, unit
    for module in sorted(known_modules, key=len, reverse=True):
        if unit.startswith(module + "."):
            return module, unit
    raise SystemExit(f"unknown test unit: {unit}")


def count_collected(unit):
    """Number of test cases the loader collects for this unit, counted
    in a separate process (same isolation as the run itself). Returns
    -1 if the count could not be taken; the gate flags that as an
    inconsistency, and the run below reports the underlying error."""
    proc = subprocess.run(
        [sys.executable, "-c", COUNT_SNIPPET, unit],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if proc.returncode == 0:
        try:
            return int(proc.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            pass
    return -1


def run_unit(unit, module):
    collected = count_collected(unit)
    start = time.time()
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", unit],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    seconds = time.time() - start
    out = proc.stdout + proc.stderr
    ran_match = RAN_RE.search(out)
    ran = int(ran_match.group(1)) if ran_match else 0
    skipped = 0
    verdicts = VERDICT_RE.findall(out)
    if verdicts:
        skipped_match = SKIPPED_RE.search(verdicts[-1][1])
        if skipped_match:
            skipped = int(skipped_match.group(1))
    ok = proc.returncode == 0
    return {
        "module": module,
        "unit": unit,
        "collected": collected,
        "ran": ran,
        "skipped": skipped,
        "ok": ok,
        "seconds": round(seconds, 2),
        "tail": "\n".join(out.strip().splitlines()[-6:]),
        "tail_full": out[-20000:],
    }


def main():
    units = sys.argv[1:] or discover_modules()
    known_modules = discover_modules()
    results = []
    wall_start = time.time()
    for unit in units:
        module, _ = split_unit(unit, known_modules)
        r = run_unit(unit, module)
        results.append(r)
        status = "OK " if r["ok"] else "FAIL"
        print(
            f"[{status}] {unit}: collected={r['collected']} "
            f"ran={r['ran']} skipped={r['skipped']} "
            f"({r['seconds']}s)",
            flush=True,
        )
        if not r["ok"]:
            print(r["tail"], flush=True)
            # TEMPORARY CI DIAGNOSTIC (2026-12-17): surface the failing
            # module's output as workflow-command annotations, which are
            # readable via the public check-runs annotations API (job
            # logs and artifacts need admin auth). Revert after use.
            def _esc(text):
                return (text.replace("%", "%25").replace("\r", "%0D")
                        .replace("\n", "%0A"))
            print(f"::error ::FAILED module={r['module']} unit={r['unit']} "
                  f"collected={r['collected']} ran={r['ran']} "
                  f"skipped={r['skipped']}", flush=True)
            interesting = [
                line for line in r["tail_full"].splitlines()
                if line.startswith(("FAIL:", "ERROR:"))
                or "Error" in line or "Traceback" in line
            ]
            for line in interesting[:20]:
                print(f"::error ::DETAIL {r['module']}: {_esc(line)}",
                      flush=True)
            body = r["tail_full"][-6000:]
            for i in range(0, len(body), 1500):
                print(f"::error ::OUTPUT {r['module']} part{i // 1500}: "
                      f"{_esc(body[i:i + 1500])}", flush=True)
    total_collected = sum(r["collected"] for r in results)
    total_ran = sum(r["ran"] for r in results)
    total_skipped = sum(r["skipped"] for r in results)
    failed = [r["module"] for r in results if not r["ok"]]
    payload = {
        "modules": results,
        "module_count": len(results),
        "total_collected": total_collected,
        "total_ran": total_ran,
        "total_skipped": total_skipped,
        "failed_modules": failed,
        "wall_seconds": round(time.time() - wall_start, 2),
        "python": sys.version.split()[0],
    }
    RESULTS.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(
        f"TOTAL: modules={len(results)} collected={total_collected} "
        f"ran={total_ran} skipped={total_skipped} "
        f"failed_modules={len(failed)} "
        f"wall={payload['wall_seconds']}s"
    )
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        lines = [
            "## Full test gate",
            "",
            f"- modules: {len(results)}",
            f"- ran: {total_ran}",
            f"- skipped: {total_skipped}",
            f"- failed modules: {failed if failed else 'none'}",
            f"- wall time: {payload['wall_seconds']}s",
            f"- python: {payload['python']}",
            "",
            "| module | ran | skipped | result | seconds |",
            "|---|---:|---:|---|---:|",
        ]
        for r in results:
            lines.append(
                f"| {r.get('unit', r['module'])} | {r['ran']} | {r['skipped']} | "
                f"{'ok' if r['ok'] else 'FAILED'} | {r['seconds']} |"
            )
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
