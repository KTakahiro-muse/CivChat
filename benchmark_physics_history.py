"""Reproducible physical-history benchmark (stdlib; no civilization data needed).

To compare revisions with the same workload, copy this script outside the
repository and run it with PYTHONPATH pointing to each checkout.
"""
import argparse
import hashlib
import json
from fractions import Fraction as F
from pathlib import Path
import resource
import tempfile
from time import perf_counter

from physics import engine as m


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=300)
    parser.add_argument("--load", type=Path, help="measure an existing physics checkpoint")
    args = parser.parse_args()
    start = perf_counter()
    if args.load:
        e = m.Engine.load(args.load)
        result = {"audit": e.audit(), "events": len(e.events)}
    else:
        target = m.Target(1, "site", "init")
        e = m.Engine([m.Branch("root", F(1),
                     {target: m.Record("0", "s0")},
                     {"s0": m.Source("s0", "experience", 1, "0")})], [], {}, 42)
        e.advance(1)
        for step in range(1, args.steps + 1):
            target = m.Target(step + 1, "site", f"test{step}")
            ranks = m.parent_order(e.active) if hasattr(m, "parent_order") else {}
            children = {}
            for bid in sorted(e.active):
                b = e._branches[bid]
                children[bid] = []
                for i in range(4):
                    sid = f"s{step}:{i}"
                    s = m.Source(sid, "experience", target.hour, str(i))
                    child = f"EARLYB:{step}:{step}:{i}:" + ranks.get(bid, bid)
                    children[bid].append(m.Branch(child, F(1, 4),
                        {**b.records, target: m.Record(s.text, s.id)},
                        {**b.sources, s.id: s}))
            e.transition(children, reason="benchmark")
            e.advance(target.hour)
        with tempfile.TemporaryDirectory() as directory:
            e.export(directory, compact=True)
            result = {"state_bytes": Path(directory, "physics_state.json").stat().st_size,
                      "journal_bytes": Path(directory, "physics.jsonl").stat().st_size,
                      "max_id_chars": max(map(len, e._branches)),
                      "actual_checksum": hashlib.sha256(repr(e._actual).encode()).hexdigest()}
    result.update(branches=len(e._branches),
                  elapsed_seconds=round(perf_counter() - start, 3),
                  peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
