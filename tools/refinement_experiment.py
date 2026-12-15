"""Reproducible synthetic and masked-journal audits of bounded refinement."""
import argparse
from collections import Counter
from fractions import Fraction as F
import hashlib
import json
from itertools import product
from pathlib import Path
import random
import sqlite3
import statistics
import sys
import time
import tracemalloc

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cohort_transition as cohort
from historical_refinement import ClosedBlock, LimitExceeded, Contradiction
import event_journal, event_archive
from event_codec import decode


def timed(fn):
    t=time.perf_counter();result=fn();return result,round(time.perf_counter()-t,6)


def synthetic():
    def equality(a,b):
        return dict(kind='table',vars=[a,b],rows=[dict(values=[v,v],weight=1) for v in ('0','1')])
    results=[]
    for n,connected,strategy in [(64,False,'enumerate'),(8,True,'enumerate'),(12,True,'enumerate'),(16,True,'enumerate'),(18,True,'enumerate'),(16,True,'tree'),(64,True,'tree'),(100,True,'tree')]:
        spec=dict(variables={str(i):['0','1'] for i in range(n)},
                  factors=[equality(str(i),str(i+1)) for i in range(n-1)] if connected else [])
        tracemalloc.start();t=time.perf_counter()
        try:
            block=ClosedBlock(spec,seed=42,strategy=strategy);elapsed=time.perf_counter()-t;_,peak=tracemalloc.get_traced_memory()
            expected=block.sample()['values']
            _,read_seconds=timed(lambda:[block.sample([str(i)]) for i in reversed(range(n))])
            assert all(block.sample([k])['values'][k]==v for k,v in expected.items())
            same=block.export();assert ClosedBlock.restore(same).sample()['values']==expected
            results.append(dict(variables=n,connected=connected,strategy=strategy,states=block.proposed_states,logical_states=block.logical_states,accepted=block.accepted_states,
                checks=block.proposed_checks,build_seconds_instrumented=round(elapsed,6),peak_bytes=peak,all_single_queries_seconds=read_seconds))
        except LimitExceeded as e:
            results.append(dict(variables=n,connected=connected,strategy=strategy,rejected=str(e),seconds=round(time.perf_counter()-t,6)))
        finally:tracemalloc.stop()
    return results


def marginal_total(distribution):
    out={}
    for k,p in distribution.items():out[sum(k)]=out.get(sum(k),F(0))+p
    return out


def kernel_test():
    grouped=0
    for state in product((0,1),repeat=6):
        counts=[sum(state[:3]),sum(state[3:])]
        assert cohort.micro_distribution(state,[3,3],3)==cohort.macro_distribution([3,3],counts,3)
        grouped+=1
    a=marginal_total(cohort.macro_distribution([3,3],[3,0],3))
    b=marginal_total(cohort.macro_distribution([3,3],[1,2],3))
    tv=sum(abs(a[k]-b[k]) for k in a)/2
    assert tv>0
    assert marginal_total(cohort.macro_distribution([3,3],[3,0],1))==marginal_total(cohort.macro_distribution([3,3],[1,2],1))
    return dict(micro_states=grouped,group_counts_exact=True,homogeneous_total_exact=True,homophilic_total_exact=False,
        witness=[[3,0],[1,2]],total_variation_fraction=str(tv),total_variation=float(tv))


def scale_test():
    # One tick is a parallel update of every individual. Same model, independently
    # drawn paths: do not expect identical observed counts from different RNG coupling.
    trials=[]
    for n,ticks in [(10_000,400),(1_000_000,400)]:
        sampler=cohort.FAST if hasattr(random.Random(),'binomialvariate') else cohort.PORTABLE
        s=cohort.new([n//2,n//2],[n//8,n//3],40001,sampler=sampler)
        _,seconds=timed(lambda:[cohort.step(s) for _ in range(ticks)])
        cohort.audit(s)
        size=len(json.dumps(s,separators=(',',':')).encode())
        # Bound the inverse-query benchmark in the large-population case.
        t=ticks if n==10_000 else 4
        rank=0;state=1
        id,query_seconds=timed(lambda:cohort.identity(s,t,0,state,rank))
        assert id==cohort.identity(json.loads(json.dumps(s)),t,0,state,rank)
        row=dict(population=n,quarters=ticks,macro_seconds=seconds,ledger_bytes=size,sampler=sampler,
                 final_ones=s['ones'],inverse_query_period=t,inverse_query_seconds=query_seconds)
        if n==1_000_000:
            _,row['inverse_query_100y_seconds']=timed(lambda:cohort.identity(s,ticks,0,1,0))
            try:import numpy
            except ImportError:row['np_allocation']='unavailable'
            else:
                accelerated=cohort.new(s['sizes'],s['initial'],s['seed'],homophily=s['homophily'],sampler=sampler,allocation=cohort.NP_ALLOC)
                for _ in range(ticks):cohort.step(accelerated)
                assert accelerated['rows']==s['rows']
                aid,row['np_inverse_query_100y_seconds']=timed(lambda:cohort.identity(accelerated,ticks,0,1,0))
                assert aid==cohort.identity(json.loads(json.dumps(accelerated)),ticks,0,1,0)
                row['np_version']=numpy.__version__;row['np_same_macro_trajectory']=True
        if n==10_000:
            def dense():
                rng=random.Random(40001);groups=[[0]*(g-k)+[1]*k for g,k in zip(s['sizes'],s['initial'])]
                for _ in range(ticks):
                    counts=[sum(x) for x in groups]
                    rates=[tuple(map(float,cohort.probabilities(s['sizes'],counts,j,s['homophily']))) for j in range(len(groups))]
                    groups=[[v^(rng.random()<rates[j][v]) for v in a] for j,a in enumerate(groups)]
                return [sum(x) for x in groups]
            row['dense_final_ones'],row['dense_seconds']=timed(dense)
            row['dense_person_steps']=n*ticks
        trials.append(row)
    return trials


def payment_block(events,field="payee"):
    # Reveal recipient candidate set and per-recipient totals; hide individual
    # payees. All amounts and totals really occurred in the masked sample.
    names=sorted({e[field] for e in events})
    variables={str(e['id']):names for e in events}
    truth={str(e['id']):e[field] for e in events}
    totals=Counter()
    for e in events:totals[e[field]]+=e['cents']
    factors=[dict(kind='linear',target=totals[k],terms={str(e['id']):{v:e['cents'] if v==k else 0 for v in names} for e in events})
             for k in names]
    return dict(variables=variables,factors=factors),truth


def payment_experiment(root):
    root=Path(root);marker=(root/'LATEST').read_text().strip()
    by_period={};stress_period={};digest=hashlib.sha256()
    with sqlite3.connect((root/'events.sqlite').resolve().as_uri()+'?mode=ro',uri=True) as db:
        rows,_=event_journal.lineage(db,marker)
        for _,segment,*_ in rows:
            sql="SELECT payload FROM events WHERE segment=? AND kind='payment' ORDER BY id"
            archived=event_archive.rows(root,db,segment,kind='payment')
            payloads=((x[3],) for x in archived) if archived is not None else db.execute(sql,(segment,))
            for payload, in payloads:
                e=json.loads(decode(payload))
                if e['cents']<=0:continue
                if e.get('payer')=='BACKGROUND' and e.get('reason')=='労働・標準事業の成果購入':
                    by_period.setdefault(e['period'],[]).append(e)
                elif e.get('payee')=='BACKGROUND' and e.get('reason')=='活動材料・設備':
                    stress_period.setdefault(e['period'],[]).append(e)
                else:continue
                digest.update(json.dumps(e,sort_keys=True,ensure_ascii=False).encode())
    results={}
    for mode in ('chronological','equal_amount_stress'):
        windows=[]
        for period,events in sorted((by_period if mode=='chronological' else stress_period).items()):
            if mode=='chronological':
                windows.extend([events[i:i+5] for i in range(0,min(len(events)-4,75),5)])
            else:
                buckets={};added=0
                for e in events:buckets.setdefault(e['cents'],[]).append(e)
                # Deliberately difficult windows: 5 distinct recipients, same payment amount.
                for _,group in sorted(buckets.items(),key=lambda kv:(-len(kv[1]),kv[0])):
                    unique={}
                    for e in group:unique.setdefault(e['payer'],e)
                    if len(unique)>=5:
                        windows.append(list(unique.values())[:5]);added+=1
                        if added==4:break
        if not windows:
            results[mode]=dict(windows=0);continue
        rows=[];t=time.perf_counter()
        for events in windows:
            spec,truth=payment_block(events,'payee' if mode=='chronological' else 'payer');b=ClosedBlock(spec,seed=40001)
            mass=b.probability(truth);assert mass>0
            sampled=b.sample()['values']
            assert sampled=={k:b.sample([k])['values'][k] for k in reversed(list(truth))}
            k=next(iter(truth));posterior=b.marginals(evidence={k:truth[k]})
            assert posterior['marginals'][k]['weights'][truth[k]]==posterior['marginals'][k]['total']
            # One connected component: conditioning on one known assignment.
            posterior_truth=b.probability(truth)/b.probability({k:truth[k]})
            rows.append(dict(legal=b.accepted_states,proposed=b.proposed_states,truth_probability=float(mass),
               exact_sample=sampled==truth,individual_accuracy=sum(sampled[k]==truth[k] for k in truth)/len(truth),
               conditioned_truth_probability=float(posterior_truth),period=events[0]['period']))
        results[mode]=dict(windows=len(rows),unique=sum(r['legal']==1 for r in rows),truth_in_support=len(rows),
          max_legal=max(r['legal'] for r in rows),total_proposed=sum(r['proposed'] for r in rows),
          mean_truth_probability=statistics.mean(r['truth_probability'] for r in rows),
          exact_sample_count=sum(r['exact_sample'] for r in rows),individual_accuracy=statistics.mean(r['individual_accuracy'] for r in rows),
          mean_conditioned_truth_probability=statistics.mean(r['conditioned_truth_probability'] for r in rows),
          wall_seconds=round(time.perf_counter()-t,6),details=rows)
    return dict(periods=sorted(by_period),eligible_wages=sum(map(len,by_period.values())),eligible_material_payments=sum(map(len,stress_period.values())),source_sha256=digest.hexdigest(),results=results)


def civchat_witness():
    """Controlled counterexample: current population update depends on detailed cohort."""
    import engine
    region='リュセ';rows=[]
    for n in (44,100,200):
        w=engine.init(42,n);engine.begin(w)
        opening=w['regions'][region]['population']
        adults=sum(engine.live(a) and a['type']=='person' and engine.site_region(w,a['location'])==region for a in w['actors'].values())
        engine.track_population(w,Counter({region:1}))
        rows.append(dict(config_actors=n,living_region_adults=adults,opening=opening,closing=w['regions'][region]['population']))
    assert len({r['closing'] for r in rows})>1
    return rows


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--run',type=Path);ap.add_argument('--out',type=Path)
    args=ap.parse_args()
    result=dict(python=sys.version.split()[0],proof=kernel_test(),scale=scale_test(),bounds=synthetic(),civchat_witness=civchat_witness())
    if args.run:result['masked_journal']=payment_experiment(args.run)
    text=json.dumps(result,ensure_ascii=False,indent=2)
    if args.out:args.out.write_text(text+'\n',encoding='utf-8')
    else:print(text)
if __name__=='__main__':main()
