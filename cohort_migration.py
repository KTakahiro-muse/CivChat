"""Conserved inter-regional age-cohort migration with deferred identities.

The graph and scenario are committed, not determined by detailed actors.
Flows are synchronous after mortality, aging and births; nobody moves
more than once in a year. Named-agent migration is a separate model.
"""
import math
from copy import deepcopy
from deferred_probability import keyed_rng

VERSION=1
MAX_RATE=1000
DEFAULT_RATE=100


def enabled(w):return 'migration' in w.get('demographic_cohorts',{})


def _region(w,site):
    x=w['sites'][site]
    return x['region'] if isinstance(x,dict) else x


def configure(w,rate_bps=DEFAULT_RATE,closures=None,sizing='unbounded'):
    import demographic_cohorts as dem
    if not dem.enabled(w):raise ValueError('cohort migration requires demographic cohorts')
    if enabled(w):raise ValueError('cohort migration already configured')
    if w['phase']!='ready' or w['period']%4:raise ValueError('migration activation requires annual boundary')
    if type(rate_bps) is not int or not 0<=rate_bps<=MAX_RATE:raise ValueError('migration rate must be 0..1000 basis points')
    if sizing not in ('unbounded','initial-destination-size'):raise ValueError('invalid settlement sizing')
    # Freeze static geography and initial real-wage proxy, not sampled trade.
    regions=w['regions'];weights={r:{} for r in sorted(regions)}
    attraction={}
    for r,x in regions.items():
        wage,cost=x['skilled_annual_wage'],x['cost_index']
        if not all(math.isfinite(v) and v>0 for v in (wage,cost)):raise ValueError('invalid initial economic inputs')
        attraction[r]=wage/cost
    for t in w['routes']:
        a,b=_region(w,t['a']),_region(w,t['b'])
        if a==b:continue
        days,fare=t['days'],t['fare']
        if not all(math.isfinite(v) and v>=0 for v in (days,fare)):raise ValueError('invalid route impedance')
        for src,dst in ((a,b),(b,a)):
            # Cost in approximate weeks of wages and transit days.
            impedance=1+days+52*fare/regions[src]['skilled_annual_wage']
            score=max(1,round(100000*attraction[dst]/impedance))
            weights[src][dst]=max(weights[src].get(dst,0),score)
    weights={r:dict(sorted(x.items())) for r,x in weights.items()}
    if closures is None:closures=[]
    if not isinstance(closures,list) or len(closures)>256:raise ValueError('invalid closure list')
    canonical=[]
    for row in closures:
        if not isinstance(row,dict) or set(row)!={'regions','start_year','end_year'}:raise ValueError('invalid closure')
        pair=row['regions'];start,end=row['start_year'],row['end_year']
        if (not isinstance(pair,list) or len(pair)!=2 or not all(isinstance(x,str) for x in pair)
            or pair[0] not in weights or pair[1] not in weights[pair[0]]
            or type(start) is not int or type(end) is not int
            or not w['period']//4<start<=end):raise ValueError('invalid corridor or closure interval')
        canonical.append(dict(regions=sorted(pair),start_year=start,end_year=end))
    canonical.sort(key=lambda x:(x['regions'],x['start_year'],x['end_year']))
    for a,b in zip(canonical,canonical[1:]):
        if a['regions']==b['regions'] and b['start_year']<=a['end_year']:raise ValueError('overlapping closures')
    w[dem.FIELD]['migration']=dict(version=VERSION,origin=w['period'],rate_bps=rate_bps,
        weights=weights,closures=canonical,flows=[])
    if sizing!='unbounded':
        w[dem.FIELD]['migration'].update(sizing=sizing,destination_size={r:x['population'] for r,x in sorted(regions.items())})


def closed(s,src,dst,period):
    pair=sorted((src,dst));year=period//4
    return any(x['regions']==pair and x['start_year']<=year<=x['end_year'] for x in s['closures'])


def age_rate(age):
    # No mobility among newborns in the year of birth. No household model.
    return 0 if age==0 else 4 if 18<=age<=46 else 1 if age>=65 else 2


def _key(w,region,period,age,dst,kind):
    return ['cohort-migration-v1',w['seed'],w['demographic_cohorts']['migration']['origin'],region,period,age,dst,kind]


def plan(w,pre,period):
    """Draw exact multinomial counts via sequential binomial conditionals.

    Draw the potential multinomial with all corridors first, then block
    designated flows. With identical opening cohorts and streams, unrelated
    route counts are pathwise unchanged. Blocked probability becomes staying.
    """
    s=w['demographic_cohorts']['migration'];size=len(next(iter(pre.values())))
    if period!=s['origin']+4*(len(s['flows'])+1):raise ValueError('migration period out of sync')
    edges=[];blocked=[]
    for src,links in sorted(s['weights'].items()):
        if not links:continue
        edge_rows={dst:[0]*size for dst in links}
        denom=4*10000*sum(links.values())
        # Sensitivity model only: scale each route's probability by a
        # sealed destination-size / current-source-size proxy, capped at 1.
        # It is not an actual housing stock or an aggregate hard capacity.
        if s.get('sizing')=='initial-destination-size':
            exposure=max(1,sum(pre[src]));denom*=exposure
            factors={dst:min(exposure,s['destination_size'][dst]) for dst in links}
        else:factors=dict.fromkeys(links,1)
        ordered=sorted(links.items())
        for age,n in enumerate(pre[src]):
            multiplier=s['rate_bps']*age_rate(age)
            if not n or not multiplier:continue
            remain=n;mass=denom
            for dst,weight in ordered:
                numerator=multiplier*weight*factors[dst]
                d=keyed_rng(*_key(w,src,period,age,dst,'count')).binomialvariate(remain,numerator/mass)
                edge_rows[dst][age]=d;remain-=d;mass-=numerator
        for dst,counts in sorted(edge_rows.items()):
            if any(counts):
                target=blocked if closed(s,src,dst,period) else edges
                target.append(dict(origin=src,destination=dst,ages=counts))
    flow=dict(period=period,edges=edges,blocked=blocked)
    import material_economy as material
    capacity=material.settlement_capacity(w,pre,period)
    if capacity is not None:
        flow['edges'],flow['capacity_blocked']=material.constrain(edges,capacity)
        flow['settlement_capacity']=capacity
    result,_,_=apply(s,pre,flow)
    return result,flow


def matrices(s,regions,flow,size):
    """Validate canonical edges, return per-region in/out and route map."""
    outgoing={r:[0]*size for r in regions};incoming={r:[0]*size for r in regions};edge_map={}
    blocked={r:[0]*size for r in regions};period=flow['period']
    for records,is_blocked,is_closed in ((flow['edges'],False,False),(flow['blocked'],True,True),(flow.get('capacity_blocked',[]),True,False)):
        previous=None
        for e in records:
            src,dst=e['origin'],e['destination'];key=(src,dst);counts=e['ages']
            if (src not in s['weights'] or dst not in s['weights'][src] or closed(s,src,dst,period)!=is_closed
                or previous is not None and key<=previous or len(counts)!=size
                or any(type(n) is not int or n<0 for n in counts) or not any(counts) or counts[0]):
                raise ValueError('invalid migration edge')
            previous=key
            if not is_blocked:edge_map[key]=counts
            for a,n in enumerate(counts):
                if is_blocked:blocked[src][a]+=n
                else:outgoing[src][a]+=n;incoming[dst][a]+=n
    cap=flow.get('settlement_capacity')
    if cap is not None:
        if set(cap)!=set(regions) or any(type(n) is not int or n<0 or sum(incoming[r])>n for r,n in cap.items()):raise ValueError('migration exceeds settlement capacity')
    elif 'capacity_blocked' in flow:raise ValueError('missing settlement capacity')
    return outgoing,incoming,edge_map,blocked


def apply(s,pre,flow):
    size=len(next(iter(pre.values())))
    out,inc,_,blocked=matrices(s,pre,flow,size)
    final={}
    for r,ages in pre.items():
        if any(o+b>x for o,b,x in zip(out[r],blocked[r],ages)):raise ValueError('migration exceeds source cohort')
        final[r]=[x-o+i for x,o,i in zip(ages,out[r],inc[r])]
    return final,out,inc


def audit_capacity(w,pre,flow):
    import material_economy as material
    expected=material.settlement_capacity(w,pre,flow['period'])
    if expected is None:
        if 'settlement_capacity' in flow or 'capacity_blocked' in flow:raise ValueError('capacity before activation')
        return
    if flow.get('settlement_capacity')!=expected:raise ValueError('settlement capacity differs from material ledger')
    # Recover potential open-corridor counts, then verify exact proportional quotas.
    merged={}
    for e in flow['edges']+flow['capacity_blocked']:
        key=(e['origin'],e['destination']);row=merged.setdefault(key,[0]*len(e['ages']))
        for a,n in enumerate(e['ages']):row[a]+=n
    potential=[dict(origin=a,destination=b,ages=v) for (a,b),v in sorted(merged.items())]
    if material.constrain(potential,expected)!=(flow['edges'],flow['capacity_blocked']):raise ValueError('invalid settlement allocation')


def row_at(w,period):
    s=w['demographic_cohorts']['migration'];i=(period-s['origin'])//4-1
    if period<=s['origin'] or (period-s['origin'])%4 or i>=len(s['flows']):raise ValueError('migration period not recorded')
    return s['flows'][i]


def _allocation(w,src,period,age,dst,n,d):
    import demographic_cohorts as dem
    return dem.make_allocation(w,_key(w,src,period,age,dst,'allocation'),n,d)


def reverse_rank(w,pre,flow,region,age,rank):
    """Final age-cohort rank -> source pre-migration rank.

    Final ranks are stayers first, followed by immigrants sorted by
    origin. Within each source the multinomial partition is a sequence
    of canonical conditional hypergeometric selections.
    """
    s=w['demographic_cohorts']['migration']
    # This hot path is age-local, avoiding a full matrix per identity-year.
    outgoing={r:[] for r in pre};incoming=[]
    for e in flow['edges']:
        src,dst=e['origin'],e['destination'];n=e['ages'][age]
        if n:
            outgoing[src].append((dst,n))
            if dst==region:incoming.append((src,n))
    stayed=pre[region][age]-sum(n for _,n in outgoing[region])
    if not 0<=rank<stayed+sum(n for _,n in incoming):raise ValueError('rank outside final cohort')
    src=region;destination=None
    if rank>=stayed:
        rank-=stayed
        for candidate,n in incoming:
            if rank<n:src=candidate;destination=region;break
            rank-=n
    # Collect the sizes at each nested partition before reversing them.
    n=pre[src][age];chain=[]
    for dst,d in outgoing[src]:
        chain.append((dst,n,d,dst==destination));n-=d
        if dst==destination:break
    if destination is not None and (not chain or not chain[-1][3]):raise ValueError('route assignment missing')
    for dst,n,d,marked in reversed(chain):
        rank=_allocation(w,src,flow['period'],age,dst,n,d).select(rank,marked=marked)
    return src,rank


def forward_rank(w,pre,flow,region,age,rank):
    """Source pre-migration rank -> final region/rank using the same partition."""
    if not 0<=rank<pre[region][age]:raise ValueError('rank outside source cohort')
    n=pre[region][age]
    for e in flow['edges']:
        if e['origin']!=region or not e['ages'][age]:continue
        dst=e['destination'];d=e['ages'][age]
        allocation=_allocation(w,region,flow['period'],age,dst,n,d)
        before=allocation.count_range(0,rank)
        if allocation.count_range(rank,rank+1):
            return dst,destination_rank(w,pre,flow,region,dst,age,before)
        rank-=before;n-=d
    return region,rank


def destination_rank(w,pre,flow,src,dst,age,rank):
    """Map a rank within a particular flow to final destination rank."""
    if type(rank) is not int or type(age) is not int or not 0<=age<len(pre[src]):
        raise ValueError('invalid migration rank')
    matching=next((e['ages'][age] for e in flow['edges'] if e['origin']==src and e['destination']==dst),0)
    if not 0<=rank<matching:raise ValueError('rank outside migration flow')
    stayed=pre[dst][age]-sum(e['ages'][age] for e in flow['edges'] if e['origin']==dst)
    return stayed+sum(e['ages'][age] for e in flow['edges'] if e['destination']==dst and e['origin']<src)+rank


def audit_config(w):
    if not enabled(w):return
    dem=w['demographic_cohorts'];s=dem['migration']
    if (s['version']!=VERSION or type(s['origin']) is not int or s['origin']%4
        or not dem['origin']<=s['origin']<=w['period'] or type(s['rate_bps']) is not int
        or not 0<=s['rate_bps']<=MAX_RATE or set(s['weights'])!=set(dem['regions'])
        or len(s['flows'])!=(w['period']-s['origin'])//4):raise ValueError('invalid migration state')
    sizing=s.get('sizing','unbounded')
    if sizing not in ('unbounded','initial-destination-size'):raise ValueError('invalid sizing model')
    if sizing=='initial-destination-size' and (set(s['destination_size'])!=set(s['weights']) or any(type(n) is not int or n<0 for n in s['destination_size'].values())):raise ValueError('invalid destination size')
    for src,links in s['weights'].items():
        if list(links)!=sorted(links) or any(dst==src or dst not in s['weights'] or src not in s['weights'][dst] or type(n) is not int or n<=0 for dst,n in links.items()):
            raise ValueError('invalid migration graph')
    past=None
    for x in s['closures']:
        pair=x['regions'];start,end=x['start_year'],x['end_year']
        if (len(pair)!=2 or pair!=sorted(pair) or pair[0] not in s['weights'] or pair[1] not in s['weights'][pair[0]]
            or type(start) is not int or type(end) is not int or not s['origin']//4<start<=end
            or past is not None and (pair,start,end)<=(past['regions'],past['start_year'],past['end_year'])
            or past is not None and pair==past['regions'] and start<=past['end_year']):raise ValueError('invalid closure state')
        past=x
    if s['flows'] and s['flows'][-1]['period']!=s['origin']+4*len(s['flows']):raise ValueError('invalid migration period')


def summary(w,period):
    f=row_at(w,period)
    return dict(period=period,edges=deepcopy(f['edges']),total=sum(sum(e['ages']) for e in f['edges']),
                blocked=deepcopy(f['blocked']),blocked_count=sum(sum(e['ages']) for e in f['blocked']),
                provenance='authoritative_cohort_migration',
                **({k:deepcopy(f[k]) for k in ('settlement_capacity','capacity_blocked')}|{'capacity_blocked_count':sum(sum(e['ages']) for e in f['capacity_blocked'])} if 'settlement_capacity' in f else {}))
