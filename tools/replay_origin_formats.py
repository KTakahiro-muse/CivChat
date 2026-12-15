"""Compare one season under v1 and v2 on disposable forks."""
import argparse,hashlib,json,sqlite3,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import run,play,engine,event_journal,event_codec,adaptive,origin_archive
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--run',type=Path,required=True)
source=parser.parse_args().run.resolve()
out=[]
with tempfile.TemporaryDirectory(prefix='origin-v2-engine-',dir=source.parent) as tmp:
 for version in (1,2):
    root=Path(tmp)/str(version);run.fork(source,root)
    origin_archive.configure(root,version)
    w,p=run.load(root)
    previous={q.get('origin_snapshot') for q in w['requests']}
    start=time.perf_counter()
    with event_journal.Capture(root,w,engine) as journal:
        p=play.advance(w,p,origin_root=root)
        play.commit(root,w,p,journal)
        segment=journal.segment
    elapsed=time.perf_counter()-start
    # Normalize only newly created provenance IDs, after checking all logical
    # origin worlds against their canonical JSON digest.
    mapping={}
    for q in w['requests']:
        k=q.get('origin_snapshot')
        if k and k not in previous and adaptive.is_origin(q):
            actual=adaptive.origin(root,q,True)
            mapping[k]=hashlib.sha256(adaptive.serialize_origin(actual)[0]).hexdigest()
    def normalize(x):
        if isinstance(x,str):return mapping.get(x,x)
        if isinstance(x,list):return [normalize(v) for v in x]
        if isinstance(x,dict):return {normalize(k):normalize(v) for k,v in x.items()}
        return x
    h=hashlib.sha256()
    with sqlite3.connect(root/'events.sqlite') as db:
        for payload, in db.execute('SELECT payload FROM events WHERE segment=? ORDER BY id',(segment,)):
            h.update(origin_archive.encode(normalize(json.loads(event_codec.decode(payload))))+b'\n')
    cp=root/(root/'LATEST').read_text().strip()
    record=dict(version=version,period=w['period'],new_origins=len(mapping),elapsed=elapsed,
        world=hashlib.sha256(origin_archive.encode(normalize(w))).hexdigest(),events=h.hexdigest(),
        physics={str(f.relative_to(cp)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted((cp/'physics').rglob('*')) if f.is_file()})
    out.append(record);print(json.dumps(record),flush=True)
equal=all(out[0][k]==out[1][k] for k in ('period','new_origins','world','events','physics'))
print(json.dumps(dict(equal=equal)),flush=True)
if not equal or not out[0]['new_origins']:raise SystemExit('diverged or no new origin to compare')
