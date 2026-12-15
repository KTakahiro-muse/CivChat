"""Measure one season on a disposable fork; emit logical replay hashes."""
import argparse
import cProfile
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine
import event_codec
import event_journal
import play
import run
from fast_storage import dumps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True, type=Path)
    parser.add_argument('--profile', type=Path)
    args = parser.parse_args()
    root = args.run.resolve()
    profile = cProfile.Profile() if args.profile else None
    result = {}
    with tempfile.TemporaryDirectory(prefix='history_benchmark_', dir=root.parent) as tmp:
        branch = Path(tmp) / 'branch'
        start = time.monotonic()
        run.fork(root, branch)
        result['fork'] = time.monotonic() - start
        start = time.monotonic()
        w, p = run.load(branch)
        result['load'] = time.monotonic() - start
        with event_journal.Capture(branch, w, engine) as journal:
            start = time.monotonic()
            if profile:
                profile.enable()
            p = play.advance(w, p, origin_root=branch)
            if profile:
                profile.disable()
            result['advance'] = time.monotonic() - start
            start = time.monotonic()
            if profile:
                profile.enable()
            play.commit(branch, w, p, journal)
            if profile:
                profile.disable()
            result['commit'] = time.monotonic() - start
            segment = journal.segment
        if profile:
            profile.dump_stats(str(args.profile))
        h = hashlib.sha256()
        with sqlite3.connect(branch / 'events.sqlite') as db:
            for payload, in db.execute('SELECT payload FROM events WHERE segment=? ORDER BY id', (segment,)):
                h.update(event_codec.decode(payload).encode())
                h.update(b'\n')
        checkpoint = branch / (branch / 'LATEST').read_text().strip()
        result.update(period=w['period'], event_seq=w['event_seq'],
                      world=hashlib.sha256(dumps(w)).hexdigest(), events=h.hexdigest(),
                      physics={str(f.relative_to(checkpoint)): hashlib.sha256(f.read_bytes()).hexdigest()
                               for f in sorted((checkpoint / 'physics').rglob('*')) if f.is_file()})
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
