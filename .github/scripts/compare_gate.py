#!/usr/bin/env python3
"""Gate baseline guard: compare ci-results.json against the recorded
baseline for the full test gate (adopted 2026-12-16).

The baseline below is the expected shape of the suite on main.
If a change intentionally adds or removes tests or modules, update
EXPECTED_TOTALS / EXPECTED_MODULES in the same change and note the
new basis here; a mismatch otherwise means the suite changed shape
silently (for example a test module disappearing, which the runner
alone would not flag).

Current basis: main after PR #59 (merge 0ead5b1) plus the U19
storage changes, counted with the unittest loader on 2026-12-16:
462 tests, 82 modules, skipped=4 with the known breakdown
test_v48 1 (year4 checkpoint), test_v49 1 (year4 checkpoint),
test_native_storage 1 (optional C accelerator not built),
test_local_llm_gemini 1 (RealHelperIntegration needs the local
gemini helper, which CI runners do not have; PR #60).
U19 adds four modules with no environment-dependent skips
(test_storage_profile 6, test_world_parts 7, test_codec_levels 4,
test_emotion_segmentation 4; 21 tests), pinned in EXPECTED_MODULES
below so their shape is guarded as well.
U15-a adds one module (test_quasi_parameters 8, no skips) on branch
impl-plan2-2026-12-16: 470 tests, 83 modules, skipped=4.
U16-a adds one module (test_residuals 4, no skips):
474 tests, 84 modules, skipped=4.
U15-b adds one module (test_quasi_parameter_analysis 5, no skips):
479 tests, 85 modules, skipped=4.
U16-b adds one module (test_reclassifications 4, no skips):
483 tests, 86 modules, skipped=4.
U16-a follow-up (failed-batch residual persistence) extends
test_residuals from 4 to 6 with no new module and no skips:
485 tests, 86 modules, skipped=4.
The drift/conversion detection unit adds one module
(test_drift_conversion_analysis 5, no skips):
490 tests, 87 modules, skipped=4.

The baseline is the CI figure: this guard runs on CI results.
Locally the same suite reports 490 tests with skipped=3, because
the real-helper integration test runs instead of skipping.

Prints MATCH/MISMATCH per check and exits 1 on any mismatch.
This script is part of the gate tooling; it is not part of the test
suite itself.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "ci-results.json"

EXPECTED_TOTALS = {"module_count": 87, "total_ran": 490, "total_skipped": 4}
EXPECTED_MODULES = {
    "test_v48": {"ran": 5, "skipped": 1},
    "test_v49": {"ran": 2, "skipped": 1},
    "test_native_storage": {"ran": 6, "skipped": 1},
    "test_local_llm_gemini": {"ran": 19, "skipped": 1},
    "test_storage_profile": {"ran": 6, "skipped": 0},
    "test_world_parts": {"ran": 7, "skipped": 0},
    "test_codec_levels": {"ran": 4, "skipped": 0},
    "test_emotion_segmentation": {"ran": 4, "skipped": 0},
    "test_quasi_parameters": {"ran": 8, "skipped": 0},
    "test_residuals": {"ran": 6, "skipped": 0},
    "test_quasi_parameter_analysis": {"ran": 5, "skipped": 0},
    "test_reclassifications": {"ran": 4, "skipped": 0},
    "test_drift_conversion_analysis": {"ran": 5, "skipped": 0},
}


def check(label, actual, expected):
    ok = actual == expected
    print(f"{'MATCH' if ok else 'MISMATCH'}: {label}: ci={actual} baseline={expected}")
    return ok


def main():
    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    all_ok = True
    for key, expected in EXPECTED_TOTALS.items():
        all_ok &= check(key, data.get(key), expected)
    all_ok &= check("failed_modules", data.get("failed_modules"), [])
    by_module = {m["module"]: m for m in data["modules"]}
    for module, expected in EXPECTED_MODULES.items():
        entry = by_module.get(module)
        if entry is None:
            print(f"MISMATCH: {module}: module missing in CI results")
            all_ok = False
            continue
        for key, exp in expected.items():
            all_ok &= check(f"{module}.{key}", entry.get(key), exp)
    print("COMPARISON:", "ALL MATCH" if all_ok else "DIFFERENCES FOUND")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
