"""Compare authoritative demographic cohorts with historical sample scaling."""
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
import conditional_history as history
import world_laws
import sf_mode
import observation


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def demographic_only(seed,law,years=100,allocation=dem.ALLOCATION):
    w=engine.init(seed,100,'summary')
    if law!='ordinary':world_laws.configure(w,law)
    dem.configure(w,allocation);start=time.perf_counter();rows=[]
    for y in range(years):
        w['period']+=3;flows=dem.advance(w);w['period']+=1
        rows.append(dict(year=y+1,population=sum(f['closing'] for f in flows.values()),
                         births=sum(f['births'] for f in flows.values()),deaths=sum(f['deaths'] for f in flows.values()),
                         age60plus=sum(sum(s['ages'][60:]) for s in w[dem.FIELD]['regions'].values())))
    elapsed=time.perf_counter()-start
    dem.audit(w,full=True)
    q=time.perf_counter();region='南湾沿岸諸国';age=50
    identity=dem.person_at(w,region,w['period'],age,0)
    elapsed_query=time.perf_counter()-q
    return dict(seed=seed,law=law,years=years,seconds=elapsed,ledger_bytes=len(json.dumps(w[dem.FIELD],separators=(',',':')).encode()),
                query_seconds=elapsed_query,identity=identity,digest=digest(w[dem.FIELD]),allocation=allocation,
                macro_digest=digest(w[dem.FIELD]['regions']),allocation_version=w[dem.FIELD].get('allocation_version'),trajectory=rows)


def actual(seed,actors,new,observer,years=5):
    w=engine.init(seed,actors,'summary');sf_mode.configure(w);observation.configure(w,observer);observation.refresh(w,engine)
    if new:dem.configure(w);history.configure(w)
    rows=[];t=time.perf_counter();p=None
    for _ in range(years*4):
        p,ok=engine.step(w,p,novelty=False);assert ok
        if w['period']%4==0:
            rows.append(dict(year=w['period']//4,population=sum(x['population'] for x in w['regions'].values()),
                regions={k:v['population'] for k,v in w['regions'].items()},
                adults=sum(engine.live(x) and x['type']=='person' for x in w['actors'].values()),
                births=w['event_counts'].get('birth',0),deaths=w['event_counts'].get('death',0),
                money_digest=digest(w['money'])))
    engine.audit(w,p)
    if new:dem.audit(w,True);history.audit(w,True)
    return dict(seed=seed,actors=actors,observer=observer,cohorts=new,seconds=time.perf_counter()-t,trajectory=rows,
                ledger_digest=digest(w[dem.FIELD]) if new else None,
                non_demographic_digest=digest([w['actors'],w['money'],w['ties'],w['objects']]))


def from_save(root):
    import run
    w,p=run.load(Path(root));dem.audit(w,True);history.audit(w,True)
    state=w[dem.FIELD];rows=[]
    for i in range(1,(w['period']-state['origin'])//4+1):
        flows=[x['flows'][i-1] for x in state['regions'].values()]
        rows.append(dict(year=flows[0]['period']//4,population=sum(x['closing'] for x in flows),
                         births=sum(x['births'] for x in flows),deaths=sum(sum(x['deaths']) for x in flows)))
    return dict(name=Path(root).name,period=w['period'],observer=w['observation']['count'],world_laws=w.get('world_laws'),
                initial_digest=digest({r:x['initial'] for r,x in state['regions'].items()}),
                digest=digest(state),trajectory=rows,age60plus=sum(sum(x['ages'][60:]) for x in state['regions'].values()),
                named_births=w['event_counts'].get('birth',0),named_deaths=w['event_counts'].get('death',0),
                opaque=len(w.get('opaque_dynamics',{}).get('lineage',{})),
                journal_bytes=(Path(root)/'events.sqlite').stat().st_size)


def check_continuation(source,destination):
    import run
    a,_=run.load(Path(source));b,_=run.load(Path(destination))
    if b['period']<=a['period'] or (b['period']-a['period'])%4:
        raise ValueError('expected later annual checkpoint')
    start=a['period']
    while a['period']<b['period']:
        a['period']+=3;dem.advance(a);a['period']+=1
    dem.audit(a,True);dem.audit(b,True)
    assert a[dem.FIELD]==b[dem.FIELD]
    return dict(start_period=start,end_period=b['period'],population=sum(x['population'] for x in b['regions'].values()),
                ledger_digest=digest(b[dem.FIELD]),matches_independent_projection=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--years',type=int,default=5);ap.add_argument('--save',action='append',default=[])
    ap.add_argument('--continuation',nargs=2,metavar=('SOURCE','DESTINATION'))
    ap.add_argument('--reuse',type=Path,help='reuse previously completed experiments and add save validation')
    args=ap.parse_args()
    if args.reuse:result=json.loads(args.reuse.read_text())
    else:
        market=[actual(42,n,new,25,args.years) for new in (False,True) for n in (100,200,400)]
        extra=actual(42,200,True,0,args.years);baseline=next(x for x in market if x['cohorts'] and x['actors']==200)
        found={x['ledger_digest'] for x in market if x['cohorts']};assert len(found)==1
        assert extra['ledger_digest']==baseline['ledger_digest']
        assert extra['non_demographic_digest']==baseline['non_demographic_digest']
        result=dict(python=platform.python_version(),engine=market+[extra],
                    population_100y=[demographic_only(seed,law) for seed in (42,43,44) for law in ('ordinary','fixed:60')],
                    audit=dict(aggregate_count_invariance=True,observer_invariance=True,named_state_observer_invariance=True))
    if not args.reuse:
        try:import numpy
        except ImportError:pass
        else:
            accelerated=demographic_only(42,'ordinary',allocation=dem.NUMPY_ALLOCATION)
            assert accelerated['macro_digest']==result['population_100y'][0]['macro_digest']
            result['optional_numpy']=accelerated
    if args.save:result['saved_full_engine']=[from_save(x) for x in args.save]
    if args.continuation:result['continuation']=check_continuation(*args.continuation)
    args.out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')

if __name__=='__main__':main()
