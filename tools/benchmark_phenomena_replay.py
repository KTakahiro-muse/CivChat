"""Compare only phenomena.advance against an explicit baseline source file.

No writes to the source run. The dense microbenchmark is synthetic; the replay
uses an idle creation-off, annual-review-off checkpoint. Hashes cover the full
ordered event stream and end world, not just headline metrics.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine
import phenomena
import play
import run
import structural_evolution as se


def encode(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()


def dense():
    w=engine.init(42,1000,'full');w['social_dynamics_version']=1;se.configure(w);engine.begin(w)
    r=random.Random(42);people=[k for k,a in w['actors'].items() if engine.live(a)]
    for n in range(900):
        group=r.sample(people,140)
        fid=phenomena.seed(w,group[0],'test',str(n),{'social':.2,'drive':.3,'explore':.15},.4)
        state=phenomena.state(w);q=state['items'][fid]
        q['members']={k:dict(weight=r.uniform(.04,.8),stance=1.,last=1) for k in group}
        for k in group[1:]:state['index'].setdefault(k,[]).append(fid)
    return w


def replay(root,seasons,fn):
    w,p=run.load(root)
    if run.gate(w):raise ValueError('resolve creation/review gates first')
    h=hashlib.sha256();count=0;phase_cpu=0.
    original=phenomena.advance
    def sink(e):
        nonlocal count
        h.update(encode(e));h.update(b'\n');count+=1
    def timed(*args,**kwargs):
        nonlocal phase_cpu
        start=time.process_time();out=fn(*args,**kwargs);phase_cpu+=time.process_time()-start;return out
    if engine.EVENT_SINK is not None:raise ValueError('nested benchmark capture')
    engine.EVENT_SINK=sink;phenomena.advance=timed
    start=time.process_time();wall=time.monotonic()
    try:
        for _ in range(seasons):
            p=play.advance(w,p,origin_root=None)
            if run.gate(w):raise ValueError('benchmark requires no external gates')
        cpu=time.process_time()-start;elapsed=time.monotonic()-wall
    finally:
        engine.EVENT_SINK=None;phenomena.advance=original
    return dict(cpu=cpu,wall=elapsed,phenomena_cpu=phase_cpu,events=count,
                event_hash=h.hexdigest(),world_hash=hashlib.sha256(encode(w)).hexdigest())


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--baseline-file',type=Path,required=True)
    ap.add_argument('--run',type=Path,help='omit to use synthetic dense phase')
    ap.add_argument('--seasons',type=int,default=20)
    ap.add_argument('--repeats',type=int,default=3)
    args=ap.parse_args()
    if args.seasons<=0 or args.repeats<=0:raise ValueError('positive duration and repeats required')
    spec=importlib.util.spec_from_file_location('previous_phenomena',args.baseline_file)
    baseline=importlib.util.module_from_spec(spec);spec.loader.exec_module(baseline)
    rows=[];fixture=None if args.run else dense()
    for i in range(args.repeats):
        variants=[('old',baseline.advance),('new',phenomena.advance)]
        if i%2:variants.reverse()
        for name,fn in variants:
            if args.run:row=replay(args.run.resolve(),args.seasons,fn)
            else:
                world=copy.deepcopy(fixture);start=time.process_time();fn(world,engine)
                row=dict(cpu=time.process_time()-start,world_hash=hashlib.sha256(encode(world)).hexdigest())
            row['variant']=name;print(json.dumps(row),flush=True);rows.append(row)
    exact=all(len({row[key] for row in rows})==1 for key in ('world_hash','event_hash','events') if key in rows[0])
    print(json.dumps(dict(exact=exact,baseline_median_cpu=statistics.median(x['cpu'] for x in rows if x['variant']=='old'),
                          optimized_median_cpu=statistics.median(x['cpu'] for x in rows if x['variant']=='new'))))
    if not exact:raise SystemExit('replay diverged')


if __name__=='__main__':main()
