#!/usr/bin/env python3
"""Build and verify a continuation bundle for a CivChat simulation run.

A bundle is the minimal directory from which run.py can continue a run:
exactly what run.fork() copies out of a source run (the LATEST
checkpoint, LATEST itself, events.sqlite and the event archive, origins,
the chunks that checkpoint references, and evolution_rules). Packing is
implemented by calling run.fork() itself, so the bundle can never drift
from what the engine actually needs to resume.

Used by the sim-run workflow in two places:
  - at the end of a segment, to publish the bundle as an artifact
    (sim-run-bundle-<run_name>) for the next segment;
  - at the start of a continuation segment, to verify the restored
    bundle against the fingerprint recorded by the previous segment
    before any advance happens.

The fingerprint fields are computed with sim_fingerprint.py's own
helpers so bundle values compare field by field with results.json.
"""
import argparse
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fingerprint(run_dir):
    fp = load_module("sim_fingerprint", os.path.join(HERE, "sim_fingerprint.py"))
    seasons = sorted(
        d for d in os.listdir(run_dir)
        if d.startswith("season-") and os.path.isdir(os.path.join(run_dir, d))
    )
    events_db = os.path.join(run_dir, "events.sqlite")
    return {
        "final_checkpoint": seasons[-1] if seasons else None,
        "checkpoint_count": len(seasons),
        "chunks": fp.chunk_listing(run_dir),
        "events_sqlite": (
            {"bytes": os.path.getsize(events_db),
             "sha256": fp.sha256_file(events_db)}
            if os.path.exists(events_db) else None
        ),
    }


def cmd_pack(args):
    sys.path.insert(0, REPO_ROOT)
    run_mod = load_module("civchat_run", os.path.join(REPO_ROOT, "run.py"))
    from pathlib import Path
    source = Path(args.run_dir).resolve()
    dest = Path(args.out).resolve()
    # run.fork raises if dest exists or nests inside the source.
    run_mod.fork(source, dest)
    info = fingerprint(str(dest))
    info["kind"] = "continuation-bundle"
    info["source_run_dir"] = os.path.basename(str(source))
    with open(os.path.join(str(dest), "bundle.json"), "w") as f:
        json.dump(info, f, indent=2, sort_keys=True)
    print(json.dumps(info, indent=2, sort_keys=True))


def cmd_verify(args):
    info = fingerprint(args.run_dir)
    problems = []
    if info["final_checkpoint"] != args.expect_checkpoint:
        problems.append(
            "final_checkpoint: got %r, expected %r"
            % (info["final_checkpoint"], args.expect_checkpoint))
    if args.expect_chunks_sha256:
        got = info["chunks"]["listing_sha256"]
        if got != args.expect_chunks_sha256:
            problems.append(
                "chunks listing_sha256: got %s, expected %s"
                % (got, args.expect_chunks_sha256))
    if args.expect_events_sha256:
        got = info["events_sqlite"]["sha256"] if info["events_sqlite"] else None
        if got != args.expect_events_sha256:
            problems.append(
                "events.sqlite sha256: got %s, expected %s"
                % (got, args.expect_events_sha256))
    if problems:
        for p in problems:
            print("bundle verification failed: " + p, file=sys.stderr)
        return 1
    print(json.dumps({"verified": True, "fingerprint": info},
                     indent=2, sort_keys=True))
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack", help="fork a run into a continuation bundle")
    p.add_argument("--run-dir", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_pack)
    v = sub.add_parser("verify", help="check a restored bundle fingerprint")
    v.add_argument("--run-dir", required=True)
    v.add_argument("--expect-checkpoint", required=True)
    v.add_argument("--expect-chunks-sha256", default=None)
    v.add_argument("--expect-events-sha256", default=None)
    v.set_defaults(func=cmd_verify)
    args = ap.parse_args()
    rc = args.func(args)
    sys.exit(rc if isinstance(rc, int) else 0)


if __name__ == "__main__":
    main()
