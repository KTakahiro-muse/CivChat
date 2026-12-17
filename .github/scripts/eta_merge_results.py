#!/usr/bin/env python3
"""Merge per-cell ETA experiment results into one table.

This is the ETA counterpart that merge_results.py cannot be: that
script merges CI full-test-gate shards (its input schema is test
modules/units, it sums ran/skipped counts, takes the max wall time
across shards, and writes a fixed ci-results.json at the repo root).
None of that matches ETA cells, whose unit is (cell, year) and whose
values must stay separate per year for the ETA fit.

Input layout: a directory whose immediate subdirectories are the
downloaded per-cell artifacts (eta-exp-output-<cell_id>/), each
holding results.json (sim_fingerprint.py output, with the cell
definition under "meta" and runner.cpu_model under "runner") and
eta_years.json (eta_factors.py output). Cells whose artifact is
missing or unreadable are listed under "missing_cells" instead of
aborting the merge, so a partial wave still yields a usable table;
pass --expect N to fail unless exactly N cells merged.

Outputs (into --out-dir):
  eta-results.json  {"cells": [...], "missing_cells": [...],
                     "cell_count": N, "year_rows": M}
  eta_years.csv     one row per (cell, year): cell_id, mode, flags,
                    cpu_model, year_index, period_from, E_k, W_mb,
                    S_mb, wall_seconds, peak_rss_mb

Usage: eta_merge_results.py COLLECTED_DIR --out-dir OUT [--expect N]
"""
import argparse
import csv
import json
import os
import sys


def load_json(path):
    with open(path) as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("collected")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--expect", type=int, default=None)
    args = ap.parse_args()

    cells = []
    missing = []
    rows = []
    for name in sorted(os.listdir(args.collected)):
        d = os.path.join(args.collected, name)
        if not os.path.isdir(d):
            continue
        rp = os.path.join(d, "results.json")
        yp = os.path.join(d, "eta_years.json")
        if not (os.path.exists(rp) and os.path.exists(yp)):
            missing.append({"artifact": name,
                            "reason": "results.json or eta_years.json missing"})
            continue
        try:
            results = load_json(rp)
            years_doc = load_json(yp)
        except Exception as e:  # unreadable artifact: record, do not abort
            missing.append({"artifact": name, "reason": "unreadable: %s" % e})
            continue
        meta = results.get("meta") or {}
        cell_id = meta.get("cell_id") or name
        cpu = (results.get("runner") or {}).get("cpu_model")
        cell = {"cell_id": cell_id, "meta": meta,
                "runner": results.get("runner"),
                "commit": results.get("commit"),
                "final_checkpoint": results.get("final_checkpoint"),
                "checkpoint_count": results.get("checkpoint_count"),
                "status": results.get("status"),
                "years": years_doc.get("years", []),
                "problems": years_doc.get("problems", [])}
        cells.append(cell)
        for y in cell["years"]:
            rows.append({
                "cell_id": cell_id,
                "mode": meta.get("mode"),
                "phase": meta.get("phase"),
                "sf_off": meta.get("sf_off"),
                "experimental": meta.get("experimental"),
                "extra_args": meta.get("extra_args"),
                "cpu_model": cpu,
                "year_index": y.get("year_index"),
                "period_from": y.get("period_from"),
                "checkpoint": y.get("checkpoint"),
                "E_k": y.get("E_k"),
                "W_mb": y.get("W_mb"),
                "S_mb": y.get("S_mb"),
                "wall_seconds": y.get("wall_seconds"),
                "peak_rss_mb": y.get("peak_rss_mb"),
            })

    if args.expect is not None and len(cells) != args.expect:
        print("ERROR: expected %d cells, merged %d (missing: %s)"
              % (args.expect, len(cells), [m["artifact"] for m in missing]),
              file=sys.stderr)
        return 1

    os.makedirs(args.out_dir, exist_ok=True)
    payload = {"cells": cells, "missing_cells": missing,
               "cell_count": len(cells), "year_rows": len(rows)}
    with open(os.path.join(args.out_dir, "eta-results.json"), "w") as f:
        json.dump(payload, f, indent=2, sort_keys=True)
    cols = ["cell_id", "mode", "phase", "sf_off", "experimental",
            "extra_args", "cpu_model", "year_index", "period_from",
            "checkpoint", "E_k", "W_mb", "S_mb", "wall_seconds",
            "peak_rss_mb"]
    with open(os.path.join(args.out_dir, "eta_years.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print("MERGED: cells=%d year_rows=%d missing=%d"
          % (len(cells), len(rows), len(missing)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
