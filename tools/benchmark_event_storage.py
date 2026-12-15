"""Compare journal insertion on actual contiguous events, using disposable DBs."""
import argparse,json,os,sqlite3,sys,tempfile,time
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import event_schema,event_journal,event_codec

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run',type=Path,required=True);ap.add_argument('--limit',type=int,default=100000)
    ap.add_argument('--repeats',type=int,default=3)
    args=ap.parse_args()
    root=args.run.resolve()
    with sqlite3.connect((root/'events.sqlite').as_uri()+'?mode=ro',uri=True) as db:
        chain,_=event_journal.lineage(db,(root/'LATEST').read_text().strip())
        events=[]
        for _,seg,first,last in chain:
            for payload, in db.execute('SELECT payload FROM events WHERE segment=? ORDER BY id LIMIT ?',(seg,args.limit-len(events))):
                events.append(json.loads(event_codec.decode(payload)))
            if len(events)>=args.limit:break
    if not events or any(b['id']!=a['id']+1 for a,b in zip(events,events[1:])):raise ValueError('requires contiguous hot input events')
    results=[]
    for i in range(args.repeats):
        for mode in ('legacy','compact_compressed','compact_raw'):
            with tempfile.TemporaryDirectory(prefix='event_storage_bench_',dir=root.parent) as tmp:
                path=Path(tmp)
                if mode=='legacy':
                    with sqlite3.connect(path/'events.sqlite') as db:db.executescript(event_schema.LEGACY)
                os.environ['CIVCHAT_HOT_EVENT_CODEC']='compressed' if mode=='compact_compressed' else 'raw'
                w={'event_seq':events[0]['id']-1}
                start=time.perf_counter()
                with event_journal.Capture(path,w,SimpleNamespace(EVENT_SINK=None)) as capture:
                    for e in events:capture.add(e)
                    w['event_seq']=events[-1]['id'];capture.publish('bench',w)
                elapsed=time.perf_counter()-start
                (path/'LATEST').write_text('bench')
                assert event_journal.query(path,limit=len(events))['events']==events[::-1]
                results.append(dict(mode=mode,trial=i,events=len(events),seconds=elapsed,bytes=(path/'events.sqlite').stat().st_size))
    print(json.dumps(results,indent=2))

if __name__=='__main__':main()
