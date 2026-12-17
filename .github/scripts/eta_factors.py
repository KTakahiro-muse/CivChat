#!/usr/bin/env python3
"""Per-year ETA factors (E, W, S) for one finished ETA experiment cell.

Reads only the cell's run directory (no writes). For each of the
--years years starting at --start-period (a period is one season;
a year is 4 periods):

  - checkpoint at the year's start: the season-* directory whose
    period equals the year's first period. The start checkpoint of
    year 1 is the checkpoint the cell forked from; with
    --checkpoint-each-year the later years' start checkpoints are in
    the run directory as well.
  - W (MB): the "bytes" field of that checkpoint's world.json.chunks.
  - S (MB): W + emotion_history.json.chunks "bytes" + the physics
    logical bytes (physics/physics_state.json file size). This is the
    same definition as extract_eta_factors.py's state_bytes(), plus
    W reported separately, as fixed by the ETA experiment plan §1.1
    (measure on the restored directory itself, never on bundle claims).
  - E (thousand events): events.sqlite event_rows counted over the
    year's 4 periods, divided by 1000.

Usage:
    eta_factors.py --run-dir DIR --start-period P [--years 3] \
        --out eta_years.json

The output also carries each year's measure file contents when the
caller passes --measure measure_y1.json --measure measure_y2.json ...
(run_measured.py records), aligned by year, so one JSON holds the
full (E, W, S, wall, peak RSS) tuple per year.
"""
import argparse
import glob
import json
import os
import sqlite3
import sys


def chunk_bytes(ckpt_dir, name):
    p = os.path.join(ckpt_dir, name)
    if not os.path.exists(p):
        return 0
    with open(p) as f:
        return int(json.load(f)["bytes"])


def factors_for_checkpoint(ckpt_dir):
    w = chunk_bytes(ckpt_dir, "world.json.chunks")
    s = w + chunk_bytes(ckpt_dir, "emotion_history.json.chunks")
    phys = os.path.join(ckpt_dir, "physics", "physics_state.json")
    if os.path.exists(phys):
        s += os.path.getsize(phys)
    return w, s


def find_checkpoint(run_dir, period):
    for d in sorted(glob.glob(os.path.join(run_dir, "season-*"))):
        base = os.path.basename(d)
        try:
            p = int(base.split("-")[1])
        except (IndexError, ValueError):
            continue
        if p == period:
            return d
    return None


def events_in_periods(run_dir, periods):
    db = os.path.join(run_dir, "events.sqlite")
    if not os.path.exists(db):
        return None
    con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
    try:
        q = "SELECT COUNT(*) FROM event_rows WHERE period IN (%s)" % ",".join(
            "?" * len(periods))
        return int(con.execute(q, periods).fetchone()[0])
    finally:
        con.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--start-period", type=int, required=True)
    ap.add_argument("--years", type=int, default=3)
    ap.add_argument("--measure", action="append", default=[],
                    help="run_measured.py JSON for year 1, 2, ... in order")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    measures = []
    for path in args.measure:
        with open(path) as f:
            measures.append(json.load(f))

    years = []
    problems = []
    for i in range(args.years):
        first = args.start_period + 4 * i
        ckpt = find_checkpoint(args.run_dir, first)
        row = {"year_index": i + 1, "period_from": first,
               "period_to": first + 3}
        if ckpt is None:
            problems.append("no checkpoint at period %d" % first)
            row.update({"checkpoint": None, "W_mb": None, "S_mb": None})
        else:
            w, s = factors_for_checkpoint(ckpt)
            row.update({"checkpoint": os.path.basename(ckpt),
                        "W_mb": round(w / 1e6, 3), "S_mb": round(s / 1e6, 3)})
        ev = events_in_periods(args.run_dir,
                               [first, first + 1, first + 2, first + 3])
        row["E_k"] = None if ev is None else round(ev / 1000.0, 3)
        if ev is None:
            problems.append("no events.sqlite in run dir")
        if i < len(measures):
            m = measures[i]
            row["wall_seconds"] = m.get("wall_seconds")
            row["peak_rss_mb"] = m.get("peak_rss_mb")
            row["exit_code"] = m.get("exit_code")
        years.append(row)

    payload = {"run_dir": os.path.basename(os.path.abspath(args.run_dir)),
               "start_period": args.start_period,
               "years": years, "problems": problems}
    with open(args.out, "w") as f:
        json.dump(payload, f, indent=2, sort_keys=True)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
