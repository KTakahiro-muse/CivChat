"""Compare v1/v2 origin storage on frozen real snapshots (no simulation mutation)."""
import argparse
import hashlib
import json
import statistics
import tempfile
import time
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import adaptive
import checkpoint_storage
import origin_archive


def measure(fn):
    start=time.perf_counter()
    result=fn()
    return result,time.perf_counter()-start


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run',required=True,type=Path)
    ap.add_argument('--period',action='append',required=True,type=int)
    ap.add_argument('--repeats',type=int,default=3)
    args=ap.parse_args()
    if args.repeats<1:ap.error('positive repeats required')
    source=args.run.resolve()
    origins={}
    for d in (source/'origins').iterdir():
        if (d/'manifest.json').is_file():
            m=json.loads((d/'manifest.json').read_bytes())
            if m.get('period') in args.period:origins[m['period']]=d,m
    if set(origins)!=set(args.period):raise ValueError('missing requested period')
    with tempfile.TemporaryDirectory(prefix='origin-format-bench-',dir=source.parent) as tmp:
        roots={n:Path(tmp)/str(n) for n in (1,2)}
        for n,r in roots.items():r.mkdir();origin_archive.configure(r,n)
        for period in args.period:
            d,m=origins[period]
            raw=checkpoint_storage.read_bytes(d/'world.json')
            expected=hashlib.sha256(raw).hexdigest()
            if expected!=d.name:raise ValueError('not a valid v1 origin')
            for version,root in roots.items():
                w=json.loads(raw)
                qs=[q for q in w['requests'] if q['id'] in m['requests']]
                _,capture=measure(lambda:adaptive.capture(root,w,None,qs))
                probes=[]
                for _ in range(args.repeats):
                    _,elapsed=measure(lambda:adaptive.verify_origins(root,qs))
                    probes.append(elapsed)
                restored,full=measure(lambda:adaptive.origin(root,qs[0],True))
                digest=hashlib.sha256(adaptive.serialize_origin(restored)[0]).hexdigest()
                if digest!=expected:raise ValueError('logical origin differs')
                pool=root/'chunks'
                print(json.dumps(dict(period=period,version=version,capture_s=capture,
                    verify_median_s=statistics.median(probes),verify_runs_s=probes,
                    full_s=full,logical_bytes=len(raw),logical_sha256=digest,
                    allocated_chunk_bytes=sum(p.stat().st_size for p in pool.iterdir()),
                    chunk_count=sum(1 for _ in pool.iterdir()))),flush=True)


if __name__=='__main__':main()
