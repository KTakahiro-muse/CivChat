#!/usr/bin/env python3
"""Run a command while measuring wall time and peak memory usage.

For CivChat simulation runs, locally and on GitHub Actions, so the
actual cost of a run can be compared against the estimate that was
registered in the run ledger before launch (see the run-estimate
section of the operations document).

Measurement method (Linux, /proc based; no external tools needed):
- wall time: monotonic clock around the child process.
- peak RSS: the child's whole process tree is sampled from /proc
  every --interval seconds and the summed resident set size is
  tracked; the peak of that sum is reported as peak_rss_bytes.
  As a cross-check, resource.getrusage(RUSAGE_CHILDREN).ru_maxrss
  (the direct child's own peak, in KiB on Linux) is also recorded.

Usage:
    run_measured.py --out measure.json [--interval 0.2] -- <cmd...>

The child's stdout/stderr are inherited. The wrapper exits with the
child's exit code. The JSON record is written even if the child
fails, as long as the wrapper itself survives.
"""
import argparse
import json
import os
import resource
import subprocess
import sys
import time
from datetime import datetime, timezone

PAGE_SIZE = os.sysconf("SC_PAGE_SIZE")


def tree_rss_bytes(root_pid):
    """Sum of RSS (bytes) over root_pid and all its descendants."""
    ppid = {}
    rss = {}
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        pid = int(name)
        try:
            with open("/proc/%d/stat" % pid, "rb") as f:
                stat = f.read().decode("utf-8", "replace")
            # comm may contain spaces/parens; fields after the last ')'
            rest = stat.rsplit(")", 1)[1].split()
            ppid[pid] = int(rest[1])
            with open("/proc/%d/statm" % pid) as f:
                rss[pid] = int(f.read().split()[1]) * PAGE_SIZE
        except (OSError, ValueError, IndexError):
            continue
    total = 0
    stack = [root_pid]
    seen = set()
    children = {}
    for pid, parent in ppid.items():
        children.setdefault(parent, []).append(pid)
    while stack:
        pid = stack.pop()
        if pid in seen:
            continue
        seen.add(pid)
        total += rss.get(pid, 0)
        stack.extend(children.get(pid, []))
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None, help="write the JSON record here")
    ap.add_argument("--interval", type=float, default=0.2,
                    help="RSS sampling interval in seconds (default 0.2)")
    ap.add_argument("cmd", nargs=argparse.REMAINDER,
                    help="command to run, after '--'")
    args = ap.parse_args()
    cmd = args.cmd
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        ap.error("no command given (use -- <cmd...>)")

    started = datetime.now(timezone.utc).isoformat()
    t0 = time.monotonic()
    proc = subprocess.Popen(cmd)
    peak = 0
    samples = 0
    while proc.poll() is None:
        try:
            peak = max(peak, tree_rss_bytes(proc.pid))
            samples += 1
        except OSError:
            pass
        time.sleep(args.interval)
    exit_code = proc.wait()
    wall = time.monotonic() - t0
    # One last sample is meaningless after exit; rusage gives the
    # direct child's own peak as a cross-check.
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    record = {
        "command": cmd,
        "started_at_utc": started,
        "wall_seconds": round(wall, 3),
        "peak_rss_bytes": peak,
        "peak_rss_mb": round(peak / 1e6, 1),
        "child_ru_maxrss_kb": ru.ru_maxrss,
        "rss_samples": samples,
        "sample_interval_seconds": args.interval,
        "exit_code": exit_code,
    }
    if args.out:
        with open(args.out, "w") as f:
            json.dump(record, f, indent=2, sort_keys=True)
    print(json.dumps({"measured": record["wall_seconds"],
                      "peak_rss_mb": record["peak_rss_mb"],
                      "exit_code": exit_code}))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
