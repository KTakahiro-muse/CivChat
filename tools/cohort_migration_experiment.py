"""Audits of migration conservation, counterfactual corridors and query costs."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine
import demographic_cohorts as dem
import cohort_migration as mig
import conditional_history as history
import observation
import sf_mode

PAIR=['リュセ','オルシア']


def digest(obj):return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def row(w,i):
    s=w[dem.FIELD];fs={r:x['flows'][i] for r,x in s['regions'].items()}
    period=next(iter(fs.values()))['period']
    f=mig.row_at(w,period) if mig.enabled(w) and period>s['migration']['origin'] else dict(edges=[],blocked=[])
    return dict(year=next(iter(fs.values()))['period']//4,population=sum(x['closing'] for x in fs.values()),
        regions={r:x['closing'] for r,x in fs.items()},births=sum(x['births'] for x in fs.values()),deaths=sum(sum(x['deaths']) for x in fs.values()),
        moved=sum(sum(x['ages']) for x in f['edges']),blocked=sum(sum(x['ages']) for x in f['blocked']),
        corridor=sum(sum(x['ages']) for x in f['edges'] if sorted((x['origin'],x['destination']))==sorted(PAIR)))


def compare_first_block(a,b,year):
    da=mig.row_at(a,year*4);db=mig.row_at(b,year*4)
    target=lambda e:sorted((e['origin'],e['destination']))==sorted(PAIR)
    assert [e for e in da['edges'] if not target(e)]==db['edges']
    assert [e for e in da['edges'] if target(e)]==db['blocked']
    return dict(year=year,removed=sum(sum(e['ages']) for e in db['blocked']),
                unchanged_other_routes=len(db['edges']),exact_other_route_age_counts=True)


def actual(n,obs,years=5,seed=42):
    w=engine.init(seed,n,'summary');sf_mode.configure(w);observation.configure(w,obs);observation.refresh(w,engine)
    dem.configure(w);mig.configure(w);history.configure(w)
    t=time.perf_counter();p=None
    for _ in range(years*4):
        p,ok=engine.step(w,p,novelty=False);assert ok
    seconds=time.perf_counter()-t
    engine.audit(w,p);dem.audit(w,True);history.audit(w,True)
    return dict(actors=n,observer=obs,seed=seed,seconds=seconds,rows=[row(w,i) for i in range(years)],
                ledger_digest=digest(w[dem.FIELD]),named_state_digest=digest([w['actors'],w['money'],w['ties'],w['objects']]),
                sampled_migration=w['event_counts'].get('migration',0))


def macro(seed,mode,allocation=dem.ALLOCATION,years=100):
    w=engine.init(seed,100,'summary');dem.configure(w,allocation)
    if mode!='none':
        mig.configure(w,100,[dict(regions=PAIR,start_year=2,end_year=50)] if mode=='closure' else [],'initial-destination-size' if mode=='sizing' else 'unbounded')
    t=time.perf_counter()
    for _ in range(years):
        w['period']+=3;dem.advance(w);w['period']+=1
    elapsed=time.perf_counter()-t
    dem.audit(w,True)
    return w,dict(seed=seed,mode=mode,allocation=allocation,seconds=elapsed,
        ledger_bytes=len(json.dumps(w[dem.FIELD],ensure_ascii=False,separators=(',',':')).encode()),
        macro_digest=digest([w[dem.FIELD]['regions'],w[dem.FIELD].get('migration')]),
        rows=[row(w,i) for i in range(years)])


def timed(fn):
    t=time.perf_counter();value=fn();return value,time.perf_counter()-t


def query_benchmark(a,b):
    period=a['period'];r='南湾沿岸諸国';age=50
    q,old=timed(lambda:dem.journey_at(a,r,period,age,0))
    z,new=timed(lambda:dem.journey_at(b,r,period,age,0))
    assert digest([a[dem.FIELD]['regions'],a[dem.FIELD]['migration']])==digest([b[dem.FIELD]['regions'],b[dem.FIELD]['migration']])
    # Queries share the exact same count replay, not a different sampling law.
    tasks=[(r,age,k) for k in range(12)]
    expected,repeated=timed(lambda:[dem.journey_at(b,x,period,y,k) for x,y,k in tasks])
    view,build=timed(lambda:dem.CohortHistoryView(b,period))
    actual,project=timed(lambda:[view.journey(*q) for q in tasks])
    assert actual==expected
    assert list(reversed([view.journey(*q) for q in reversed(tasks)]))==expected
    f=mig.row_at(b,period);e=max(f['edges'],key=lambda x:sum(x['ages']))
    a0=max(range(len(e['ages'])),key=lambda x:e['ages'][x])
    migrant,migrant_seconds=timed(lambda:dem.migrant_at(b,period,e['origin'],e['destination'],a0,0))
    return dict(standard_seconds=old,numpy_seconds=new,numpy_version=b[dem.FIELD]['allocation_version'],
        standard_identity=q,numpy_identity=z,batch_queries=len(tasks),repeated_seconds=repeated,
        view_build_seconds=build,view_query_seconds=project,migrant_seconds=migrant_seconds,migrant=migrant,
        same_macro=True,query_order_invariant=True)


def saved(root):
    import run
    w,p=run.load(Path(root));dem.audit(w,True);history.audit(w,True)
    n=(w['period']-w[dem.FIELD]['origin'])//4
    return w,dict(name=Path(root).name,period=w['period'],rows=[row(w,i) for i in range(n)],
        ledger_digest=digest(w[dem.FIELD]),named_migration=w['event_counts'].get('migration',0),
        opaque_phenomena=len(w.get('opaque_dynamics',{}).get('lineage',{})),journal_bytes=(Path(root)/'events.sqlite').stat().st_size)


def check_late(source,destination):
    import run
    a,_=run.load(Path(source));b,_=run.load(Path(destination));start=a['period']
    assert b['period']==start+4 and b[dem.FIELD]['migration']['origin']==start
    count=0
    for r,x in a[dem.FIELD]['regions'].items():
        assert dem.trace(a,r,start)==dem.trace(b,r,start)
        for age,n in enumerate(x['ages']):
            if n and age in (0,18,30,60):
                assert dem.person_at(a,r,start,age,0)==dem.person_at(b,r,start,age,0);count+=1
    mig.configure(a);a['period']+=3;dem.advance(a);a['period']+=1
    assert a[dem.FIELD]==b[dem.FIELD]
    dem.audit(b,True);history.audit(b,True)
    return dict(start=start,end=b['period'],prior_identity_checks=count,identical_projection=True,row=row(b,(start-b[dem.FIELD]['origin'])//4))


def example_journey(w):
    period=w['period'];flow=mig.row_at(w,period)
    e=max(flow['edges'],key=lambda x:sum(x['ages']))
    age=30
    q=dem.migrant_at(w,period,e['origin'],e['destination'],age,0);i=q['identity']
    f=dem.follow_at(w,i['region'],i['origin_period'],i['origin_age'],i['origin_rank'],period)
    assert f['alive'] and f['end']==q['end'] and f['moves']==q['moves']
    return dict(backward=q,forward=f)


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--late',nargs=2,metavar=('SOURCE','DESTINATION'))
    ap.add_argument('--sizing',action='store_true',help='add destination size proxy sensitivity run')
    ap.add_argument('--reuse',type=Path);ap.add_argument('--save',nargs=2,metavar=('OPEN','CLOSED'))
    args=ap.parse_args()
    if args.reuse:result=json.loads(args.reuse.read_text())
    else:
        runs=[actual(n,25) for n in (100,200,400)]+[actual(200,0)]
        assert len({r['ledger_digest'] for r in runs})==1
        assert runs[1]['named_state_digest']==runs[-1]['named_state_digest']
        result=dict(python=platform.python_version(),engine=runs,macro=[])
        a=None
        for seed in (42,43,44):
            for mode in ('open','closure'):
                w,record=macro(seed,mode);result['macro'].append(record)
                if seed==42 and mode=='open':a=w
                if seed==42 and mode=='closure':result['macro_first_closure']=compare_first_block(a,w,2)
        _,record=macro(42,'none');result['macro'].append(record)
        try:import numpy
        except ImportError:pass
        else:
            b,record=macro(42,'open',dem.NUMPY_ALLOCATION)
            result['numpy']=dict(seconds=record['seconds'],macro_digest=record['macro_digest'],ledger_bytes=record['ledger_bytes'])
            result['queries']=query_benchmark(a,b)
    if args.sizing:
        _,record=macro(42,'sizing');result['sizing']=record
    if args.save:
        a,ar=saved(args.save[0]);b,br=saved(args.save[1])
        assert ar['rows'][0]==br['rows'][0]
        result['full_engine']=[ar,br]
        result['full_first_closure']=compare_first_block(a,b,2)
        result['full_journey_example']=example_journey(a)
    if args.late:result['late_activation']=check_late(*args.late)
    args.out.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n')

if __name__=='__main__':main()
