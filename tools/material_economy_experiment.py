"""Reproducible aggregate material and demographic feedback experiments."""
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
import material_economy as mat
import opaque_dynamics as opaque
import causal_opportunities as causal
import observation
import sf_mode
import world_laws


def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def scenario(mode):
    if mode=='drought':return {'shocks':[dict(region='オルシア',commodity='food',start_period=5,end_period=12,bps=2000)]}
    if mode=='closure':return {'closures':[dict(regions=['リュセ','オルシア'],start_period=5,end_period=12)]}
    return {}


def setup(seed,n,mode,observers=None,with_opaque=False):
    w=engine.init(seed,n,'summary');sf_mode.configure(w,False);dem.configure(w);mig.configure(w)
    if observers is not None:observation.configure(w,observers);observation.refresh(w,engine)
    if mode=='fixed':world_laws.configure(w,'fixed:60','public')
    if mode!='uncapped':mat.configure(w,scenario(mode))
    if with_opaque:opaque.configure(w)
    return w


def record(w,mode,seconds):
    period=w['period'];migration=mig.row_at(w,period)
    data=dict(mode=mode,seed=w['seed'],actors=w['config']['actors'],years=period//4,seconds=seconds,
        regions={r:x['population'] for r,x in w['regions'].items()},
        population=sum(x['population'] for x in w['regions'].values()),
        census_sha256=digest(w[dem.FIELD]),material_sha256=digest(w.get(mat.FIELD)),
        census_bytes=len(json.dumps(w[dem.FIELD],ensure_ascii=False,separators=(',',':')).encode()),
        material_bytes=len(json.dumps(w.get(mat.FIELD),ensure_ascii=False,separators=(',',':')).encode()),
        migration_total=sum(sum(sum(e['ages']) for e in f['edges']) for f in w[dem.FIELD]['migration']['flows']),
        shortage_blocked_total=sum(sum(sum(e['ages']) for e in f.get('shortage_blocked',[])) for f in w[dem.FIELD]['migration']['flows']))
    if mat.enabled(w):
        data['annual']=[]
        for i in range(period//4):
            p=(i+1)*4;rr={r:x['flows'][i] for r,x in w[dem.FIELD]['regions'].items()}
            rows=w[mat.FIELD]['quarters'][p-4:p]
            f=mig.row_at(w,p)
            data['annual'].append(dict(year=i+1,population=sum(x['closing'] for x in rr.values()),
                hub=rr['リュセ']['closing'],births=sum(x['births'] for x in rr.values()),deaths=sum(sum(x['deaths']) for x in rr.values()),
                food_unmet_bps={r:x['food_shortage_bps'] for r,x in rr.items()},
                moved=sum(sum(e['ages']) for e in f['edges']),shortage_blocked=sum(sum(e['ages']) for e in f['shortage_blocked']),
                shipments={k:sum(x['units'] for q in rows for x in q['shipments'] if x['commodity']==k) for k in mat.COMMODITIES},
                food_capacity={r:x['commodities']['food']['next_capacity'] for r,x in rows[-1]['regions'].items()}))
    return data


def actual(n,observers,years=5,mode='open'):
    w=setup(42,n,mode,observers,True);p=None;t=time.perf_counter()
    for _ in range(years*4):
        p,ok=engine.step(w,p,novelty=False);assert ok
    elapsed=time.perf_counter()-t
    engine.audit(w,p);dem.audit(w,True);mat.audit(w,True);causal.audit(w,True);opaque.audit(w,True)
    r=record(w,mode,elapsed);r['observers']=observers
    r['named_sha256']=digest([w['actors'],w['money'],w['ties'],w['objects']])
    r['opaque_records']=len(w[causal.FIELD]['records'])
    return r


def macro(seed,mode,years=100):
    w=setup(seed,100,mode);t=time.perf_counter()
    for _ in range(years*4):
        if mat.enabled(w):mat.advance(w)
        if w['period']%4==3:dem.advance(w)
        w['period']+=1
    elapsed=time.perf_counter()-t
    dem.audit(w,True);mat.audit(w,True)
    return record(w,mode,elapsed)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--years',type=int,default=100);args=p.parse_args()
    result=dict(python=platform.python_version(),engine=[],macro=[])
    for n,o,m in [(100,25,'open'),(200,25,'open'),(400,25,'open'),(200,0,'open'),(200,25,'drought'),(200,25,'closure')]:
        r=actual(n,o,mode=m);result['engine'].append(r);print('engine',n,o,m,round(r['seconds'],3),r['population'],flush=True)
    open_runs=result['engine'][:4]
    assert len({r['material_sha256'] for r in open_runs})==len({r['census_sha256'] for r in open_runs})==1
    assert open_runs[1]['named_sha256']==open_runs[3]['named_sha256']
    for seed in [42,43,44]:
        for mode in ['uncapped','open']+(['drought','closure','fixed'] if seed==42 else []):
            r=macro(seed,mode,args.years);result['macro'].append(r);print('macro',seed,mode,round(r['seconds'],3),r['population'],r['regions']['リュセ'],flush=True)
    args.out.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n')


if __name__=='__main__':main()
