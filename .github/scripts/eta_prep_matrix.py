#!/usr/bin/env python3
"""Validate ETA experiment cell definitions and emit a GitHub Actions matrix.

Used by .github/workflows/eta-exp.yml in its prep job. The workflow
dispatch carries the cell list as a JSON string (workflow_dispatch has
no array input); this script is the single place that validates it, so
the same validation can be run locally before dispatch:

    eta_prep_matrix.py --cells '<json>' \
        --matrix-out matrix.json --cells-out cells.json

Cell schema (all fields optional except cell_id and mode; defaults
below match the ETA experiment plan's baseline conditions):

    cell_id                 required, ^[A-Za-z0-9][A-Za-z0-9._-]*$
    mode                    "fresh" | "continue"   (required)
    years                   must be 3 (the plan fixes 3-year blocks)
    phase                   default "off" (on stops at the gate)
    annual_review           default "off" (must be explicit)
    sf_off                  default false (fresh only; ignored on continue)
    experimental            default false
    extra_args              default "" (simple flags only; --llm-propose
                            and any --llm-* flag are rejected, as are
                            quoting characters)
    start_checkpoint        informational: "year0" for fresh, the
                            season-NNNNNN-* name for continue
    source_bundle_artifact  continue only, required there
    source_bundle_run_id    continue only, required there
    expect_checkpoint       continue only, required there
    expect_chunks_sha256    continue only, optional
    expect_events_sha256    continue only, optional

Exits non-zero with one error per line on stderr if any cell is bad.
On success, matrix.json holds {"include": [cell, ...]} with every
default filled in, and cells.json holds the same list.
"""
import argparse
import json
import re
import sys

CELL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
CHECKPOINT_RE = re.compile(r"^season-\d{6}-[0-9a-f]+$")

DEFAULTS = {
    "years": 3,
    "phase": "off",
    "annual_review": "off",
    "sf_off": False,
    "experimental": False,
    "extra_args": "",
    "start_checkpoint": "",
    "source_bundle_artifact": "",
    "source_bundle_run_id": "",
    "expect_checkpoint": "",
    "expect_chunks_sha256": "",
    "expect_events_sha256": "",
}


def validate(cells):
    errors = []
    seen = set()
    out = []
    if not isinstance(cells, list) or not cells:
        return None, ["cells must be a non-empty JSON array"]
    for i, raw in enumerate(cells):
        where = "cell[%d]" % i
        if not isinstance(raw, dict):
            errors.append("%s: not an object" % where)
            continue
        cell = dict(DEFAULTS)
        unknown = sorted(set(raw) - set(DEFAULTS) - {"cell_id", "mode"})
        if unknown:
            errors.append("%s: unknown fields %s" % (where, unknown))
        cell.update(raw)
        cid = cell.get("cell_id", "")
        if not isinstance(cid, str) or not CELL_ID_RE.match(cid):
            errors.append("%s: bad cell_id %r" % (where, cid))
        elif cid in seen:
            errors.append("%s: duplicate cell_id %r" % (where, cid))
        seen.add(cid)
        mode = cell.get("mode")
        if mode not in ("fresh", "continue"):
            errors.append("%s (%s): mode must be fresh|continue" % (where, cid))
        if cell["years"] != 3:
            errors.append(
                "%s (%s): years must be 3 (plan fixes 3-year blocks), got %r"
                % (where, cid, cell["years"]))
        if cell["phase"] not in ("off", "on", "keep", "alternating"):
            errors.append("%s (%s): bad phase %r" % (where, cid, cell["phase"]))
        if cell["phase"] == "on":
            errors.append(
                "%s (%s): phase=on stops at the creation gate and is not "
                "allowed for unattended ETA cells" % (where, cid))
        if cell["annual_review"] not in ("off", "on"):
            errors.append(
                "%s (%s): bad annual_review %r" % (where, cid, cell["annual_review"]))
        for flag in ("sf_off", "experimental"):
            if not isinstance(cell[flag], bool):
                errors.append("%s (%s): %s must be a boolean" % (where, cid, flag))
        extra = cell["extra_args"]
        if not isinstance(extra, str):
            errors.append("%s (%s): extra_args must be a string" % (where, cid))
            extra = ""
        if any(ch in extra for ch in "\"'\\|;&`$()<>"):
            errors.append(
                "%s (%s): extra_args must be simple flags only (no quoting "
                "or shell metacharacters)" % (where, cid))
        tokens = extra.split()
        for tok in tokens:
            if tok == "--llm-propose" or tok.startswith("--llm-"):
                errors.append(
                    "%s (%s): %s is rejected (gate-interactive/local only)"
                    % (where, cid, tok))
            if tok in ("--years", "--out", "--run", "--start"):
                errors.append(
                    "%s (%s): %s must not appear in extra_args; the harness "
                    "owns run naming and the 3-year structure"
                    % (where, cid, tok))
        if mode == "continue":
            for req in ("source_bundle_artifact", "source_bundle_run_id",
                        "expect_checkpoint"):
                if not cell[req]:
                    errors.append(
                        "%s (%s): continue mode requires %s" % (where, cid, req))
            if cell["expect_checkpoint"] and not CHECKPOINT_RE.match(
                    str(cell["expect_checkpoint"])):
                errors.append(
                    "%s (%s): expect_checkpoint must look like "
                    "season-NNNNNN-<hex>, got %r"
                    % (where, cid, cell["expect_checkpoint"]))
            if cell["start_checkpoint"] and cell["start_checkpoint"] != cell["expect_checkpoint"]:
                errors.append(
                    "%s (%s): start_checkpoint should equal expect_checkpoint "
                    "for continue cells" % (where, cid))
            cell["start_checkpoint"] = cell["expect_checkpoint"]
        if mode == "fresh":
            if cell["source_bundle_artifact"] or cell["source_bundle_run_id"]:
                errors.append(
                    "%s (%s): fresh cells must not carry bundle fields"
                    % (where, cid))
            cell["start_checkpoint"] = "year0"
        out.append(cell)
    return (None if errors else out), errors


def main():
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--cells", help="cell list as a JSON string")
    src.add_argument("--cells-file",
                     help="read the cell list JSON from this file instead "
                          "(fallback if a large cell list exceeds the "
                          "workflow_dispatch input limits)")
    ap.add_argument("--matrix-out", required=True)
    ap.add_argument("--cells-out", required=True)
    args = ap.parse_args()
    raw = args.cells
    if args.cells_file:
        with open(args.cells_file) as f:
            raw = f.read()
    try:
        cells = json.loads(raw)
    except json.JSONDecodeError as e:
        print("cells is not valid JSON: %s" % e, file=sys.stderr)
        return 1
    validated, errors = validate(cells)
    if errors:
        for e in errors:
            print("ERROR: " + e, file=sys.stderr)
        return 1
    with open(args.matrix_out, "w") as f:
        json.dump({"include": validated}, f, indent=2, sort_keys=True)
    with open(args.cells_out, "w") as f:
        json.dump(validated, f, indent=2, sort_keys=True)
    print("validated %d cell(s): %s"
          % (len(validated), ", ".join(c["cell_id"] for c in validated)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
