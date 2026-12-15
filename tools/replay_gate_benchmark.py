"""Replay frozen annual gates on a disposable fork and compare every committed state."""
import argparse
import contextlib
import hashlib
import json
import resource
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
import gate_session
import event_journal
import event_codec


def lineage(root):
    with sqlite3.connect(root/'events.sqlite') as db:
        latest=(root/'LATEST').read_text().strip()
        rows=event_journal.lineage(db,latest)[0]
        # lineage returns parent names; the child is the next row's parent.
        return [(child,*row[1:]) for row,child in zip(rows,[r[0] for r in rows[1:]]+[latest])]


def checkpoint_signature(root, name):
    folder = root/name
    result = {}
    for file in sorted(folder.rglob('*')):
        if not file.is_file():
            continue
        key = str(file.relative_to(folder))
        if key.endswith('.chunks'):
            meta = json.loads(file.read_bytes())
            result[key[:-7]] = (meta['sha256'], meta['bytes'])
        else:
            result[key] = hashlib.sha256(file.read_bytes()).hexdigest()
    return result


def events_signature(root, segment):
    digest = hashlib.sha256()
    with sqlite3.connect(root/'events.sqlite') as db:
        for event_id, period, kind, payload in db.execute(
            'SELECT id,period,kind,payload FROM events WHERE segment=? ORDER BY id',(segment,)):
            digest.update(json.dumps([event_id,period,kind],ensure_ascii=False).encode())
            digest.update(event_codec.decode(payload).encode())
            digest.update(b'\n')
    return digest.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source',type=Path,required=True)
    ap.add_argument('--reference',type=Path,required=True)
    ap.add_argument('--inputs',type=Path,required=True)
    ap.add_argument('--years',type=int,default=5)
    ap.add_argument('--reload',action='store_true',help='baseline: reload each gate')
    args = ap.parse_args()
    source, reference = args.source.resolve(), args.reference.resolve()
    source_marker = (source/'LATEST').read_text().strip()
    ref_rows = lineage(reference)
    ref_rows = ref_rows[next(i for i,r in enumerate(ref_rows) if r[0]==source_marker)+1:]
    start = int(source_marker.split('-')[1])
    index = 0
    times = []
    with tempfile.TemporaryDirectory(prefix='gate-replay-',dir=source.parent) as directory:
        branch = Path(directory)/'branch'
        run.fork(source,branch)
        (branch/'plan.json').write_text(json.dumps(dict(start=start,target=start+args.years*4,segments=[dict(end=start+args.years*4,phase='keep')])))
        session = gate_session.Session(branch)
        for year in range(start//4+1,start//4+1+args.years):
            for command,prefix in [('resume',None),('batch-propose','proposals'),('batch-answer','answers'),('review','review')]:
                data=json.loads((args.inputs/f'{prefix}{year}.json').read_bytes()) if prefix else None
                if args.reload:
                    session = gate_session.Session(branch)
                t = time.perf_counter()
                with contextlib.redirect_stdout(sys.stderr):
                    result=session.execute({'command':command,'data':data})
                seconds=time.perf_counter()-t
                actual=(branch/'LATEST').read_text().strip()
                expected,seg,first,last=ref_rows[index]
                index+=1
                actual_sig=checkpoint_signature(branch,actual)
                expected_sig=checkpoint_signature(reference,expected)
                differences=[k for k in set(actual_sig)|set(expected_sig) if actual_sig.get(k)!=expected_sig.get(k)]
                new_row=lineage(branch)[-1]
                same_events=(new_row[2:]==(first,last) and events_signature(branch,new_row[1])==events_signature(reference,seg))
                row=dict(year=year,command=command,seconds=seconds,checkpoint=not differences,events=same_events,differences=differences,rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
                print(json.dumps(row),flush=True)
                if differences or not same_events:
                    raise SystemExit('first replay divergence')
                times.append(seconds)
        print(json.dumps(dict(total_seconds=sum(times),gates=index,reload=args.reload)),flush=True)


if __name__=='__main__':
    main()
