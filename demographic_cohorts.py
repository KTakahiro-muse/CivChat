"""Opt-in authoritative age-cohort population ledger, separate from named actors.

Region/age/year counts are material outcomes. Named agents are still a separate
economic/social micro-model, not an identified subset of this ledger.
"""
from fractions import Fraction
import math
import platform

from deferred_probability import Allocation, keyed_rng
import child_mortality
import world_laws
import cohort_migration as migration
import material_economy as material

FIELD='demographic_cohorts'
VERSION=1
MAX_AGE=150
SAMPLER='python-binomial-v1'
ALLOCATION='conditional-v1'
NUMPY_ALLOCATION='numpy-pcg64-hypergeom-v1'


def enabled(w):return FIELD in w


def runtime_label():
    """Runtime identity at the granularity that can change the sampler.

    Only major.minor is stored and compared: patch releases within a
    minor series produce byte-identical ledgers (verified between
    3.12.3 and 3.12.16 -- ages, flows and rates all equal), while the
    full patch string made world digests differ across patch versions
    even when every computed value was identical (the PR #97
    flag-baseline CI failure: the golden was recorded under 3.12.3,
    CI resolves "3.12" to the latest patch). Minor-series changes can
    alter RNG details, so they still invalidate the ledger.
    """
    return '.'.join(platform.python_version_tuple()[:2])


def _runtime_matches(stored):
    # Worlds saved before the label was normalized carry the full
    # patch string; compare at major.minor granularity on both sides.
    return (isinstance(stored,str)
            and stored.split('.')[:2]==list(platform.python_version_tuple()[:2]))


def ordinary_hazard(age):
    """Death before aging for minors, after aging for adults (as in engine)."""
    if age==MAX_AGE:return 1.
    if age<18:return child_mortality.chance(age)
    return min(.35,.004+max(0,age+1-45)**2*.000065)


def initial_ages(n,birth_rate,death_rate):
    """Synthetic stable-ish age distribution from existing hazard and net rates.

    The initial distribution is a model assumption, not recovered prehistory.
    Largest-remainder allocation ensures exact integer population conservation.
    """
    if type(n) is not int or n<0:raise ValueError('invalid population')
    growth=1+(birth_rate-death_rate)/1000
    if not math.isfinite(growth) or growth<=0:raise ValueError('invalid demographic rates')
    weights=[1.]
    for age in range(MAX_AGE):weights.append(weights[-1]*(1-ordinary_hazard(age))/growth)
    # Normalize with rational arithmetic to avoid losing people in rounding.
    weights=[Fraction(x) for x in weights];total=sum(weights)
    exact=[n*x/total for x in weights];out=[int(x) for x in exact]
    for i in sorted(range(len(out)),key=lambda i:(-(exact[i]-out[i]),i))[:n-sum(out)]:out[i]+=1
    return out


def calibrated_rates(ages,birth_rate,death_rate):
    """Match initial expected crude rates; do not continuously re-normalize."""
    if not all(math.isfinite(x) and 0<=x<=1000 for x in (birth_rate,death_rate)):
        raise ValueError('invalid demographic rates')
    n=sum(ages)
    if not n:return 1.,0.
    target=n*death_rate/1000
    def deaths(scale):return sum(k*(1. if a==MAX_AGE else min(1.,ordinary_hazard(a)*scale)) for a,k in enumerate(ages))
    if target<ages[MAX_AGE] or target>deaths(250.):raise ValueError('unattainable death baseline')
    lo,hi=0.,250.
    for _ in range(60):
        mid=(lo+hi)/2
        if deaths(mid)<target:lo=mid
        else:hi=mid
    scale=(lo+hi)/2
    # Fertile opening ages 17..45 become ages 18..46 after deaths.
    fertile=sum(ages[a]*(1-min(1.,ordinary_hazard(a)*scale)) for a in range(17,46))
    target_birth=n*birth_rate/1000
    if target_birth>fertile:raise ValueError('unattainable birth baseline')
    return scale,target_birth/fertile if fertile else 0.


def configure(w,allocation=ALLOCATION):
    if enabled(w):raise ValueError('demographic cohorts already enabled')
    if w['period']%4 or w['phase']!='ready':raise ValueError('enable at a completed year boundary')
    if not w.get('pop_tracked'):
        raise ValueError('demographic cohorts require tracked population accounting')
    if not hasattr(keyed_rng('version'),'binomialvariate'):
        raise ValueError('demographic cohort experiment requires Python 3.12+')
    if allocation not in (ALLOCATION,NUMPY_ALLOCATION):raise ValueError('invalid allocation strategy')
    allocation_version=None
    if allocation==NUMPY_ALLOCATION:
        import numpy as np
        allocation_version=np.__version__
    regions={}
    for region,reg in sorted(w['regions'].items()):
        b,d=reg['birth_rate_per_thousand'],reg['death_rate_per_thousand']
        ages=initial_ages(reg['population'],b,d)
        scale,fertility=calibrated_rates(ages,b,d)
        regions[region]=dict(initial=ages[:],ages=ages,death_scale=scale,fertility=fertility,
                             baseline_birth_rate=b,baseline_death_rate=d,flows=[])
    w[FIELD]=dict(version=VERSION,origin=w['period'],sampler=SAMPLER,allocation=allocation,
                  python=runtime_label(),regions=regions)
    if allocation_version is not None:w[FIELD]['allocation_version']=allocation_version
    audit(w,full=True)


def key(w,region,period,kind,*parts):
    return ['demographic-cohorts-v1',w['seed'],w[FIELD]['origin'],region,period,kind,*parts]


def _count(n,p,w,region,period,kind,*parts):
    return keyed_rng(*key(w,region,period,kind,*parts)).binomialvariate(n,p)


def transition(ages,deaths,births):
    if len(ages)!=MAX_AGE+1 or len(deaths)!=len(ages) or type(births) is not int or births<0:
        raise ValueError('invalid age flow')
    if any(type(n) is not int or type(d) is not int or not 0<=d<=n for n,d in zip(ages,deaths)) or deaths[-1]!=ages[-1]:
        raise ValueError('invalid mortality flow')
    if births>sum(ages[a]-deaths[a] for a in range(17,46)):raise ValueError('birth count exceeds fertile survivors')
    return [births]+[n-d for n,d in zip(ages[:-1],deaths[:-1])]


def advance(w):
    """Commit one annual transition before the named-agent annual update."""
    s=w[FIELD];p=w['period']+1
    if not _runtime_matches(s['python']):
        raise ValueError('demographic runtime or population mode changed')
    if p<=s['origin'] or (p-s['origin'])%4:raise ValueError('not an annual transition')
    fixed=world_laws.fixed_age(w);result={}
    # Compute/validate all rows before mutating any region.
    for region,state in s['regions'].items():
        ages=state['ages']
        if len(state['flows'])!=(p-s['origin'])//4-1 or sum(ages)!=w['regions'][region]['population']:
            raise ValueError('demographic ledger out of sync')
        shortage=material.food_shortage_bps(w,region,p) if material.enabled(w) else 0
        ds=[]
        for a,n in enumerate(ages):
            if fixed is not None:ds.append(n if a+1>=fixed else 0)
            elif a==MAX_AGE:ds.append(n)
            else:ds.append(_count(n,min(1.,ordinary_hazard(a)*state['death_scale']*(1+2*shortage/10000)),w,region,p,'death-count',a))
        fertile=sum(ages[a]-ds[a] for a in range(17,46))
        births=_count(fertile,state['fertility']*max(.1,1-1.5*shortage/10000),w,region,p,'birth-count')
        closing=transition(ages,ds,births)
        flow=dict(period=p,opening=sum(ages),closing=sum(closing),deaths=ds,births=births,fixed_age=fixed)
        if material.enabled(w):flow['food_shortage_bps']=shortage
        result[region]=(closing,flow)
    if migration.enabled(w):
        closing,moves=migration.plan(w,{r:x[0] for r,x in result.items()},p)
        _,out,inc=migration.apply(s['migration'],{r:x[0] for r,x in result.items()},moves)
        for region,(pre,flow) in list(result.items()):
            flow.update(emigrants=sum(out[region]),immigrants=sum(inc[region]),closing=sum(closing[region]))
            result[region]=(closing[region],flow)
        s['migration']['flows'].append(moves)
    for region,(closing,flow) in result.items():
        state=s['regions'][region];state['ages']=closing;state['flows'].append(flow)
        w['regions'][region]['population']=flow['closing']
    return {r:{'period':f['period'],'opening':f['opening'],'closing':f['closing'],
                'births':f['births'],'deaths':sum(f['deaths']),'fixed_age':f['fixed_age'],
                **{k:f[k] for k in ('emigrants','immigrants','food_shortage_bps') if k in f}}
            for r,(_,f) in result.items()}


def _index(w,region,period):
    s=w[FIELD];state=s['regions'][region]
    if type(period) is not int or period<s['origin'] or (period-s['origin'])%4:
        raise ValueError('need a cohort annual boundary')
    i=(period-s['origin'])//4
    if i>len(state['flows']):raise ValueError('period not recorded')
    return state,i


def trace_all(w,period):
    """Replay all regions together because mobility couples their censuses."""
    s=w[FIELD];first=next(iter(s['regions']));_,n=_index(w,first,period)
    values=[{r:x['initial'][:] for r,x in s['regions'].items()}];pres=[]
    for i in range(n):
        p=s['origin']+4*(i+1);pre={}
        for r,x in s['regions'].items():
            f=x['flows'][i]
            if f['period']!=p or f['opening']!=sum(values[-1][r]):raise ValueError('invalid opening cohort')
            fixed=f['fixed_age'];ages=values[-1][r]
            if fixed is not None and f['deaths']!=[k if a+1>=fixed else 0 for a,k in enumerate(ages)]:
                raise ValueError('fixed mortality inconsistent')
            pre[r]=transition(ages,f['deaths'],f['births'])
        if migration.enabled(w) and p>s['migration']['origin']:
            flow=migration.row_at(w,p)
            if flow['period']!=p:raise ValueError('invalid migration interval')
            migration.audit_flow(w,pre,flow)
            final,out,inc=migration.apply(s['migration'],pre,flow)
            for r,x in s['regions'].items():
                f=x['flows'][i]
                if f.get('emigrants')!=sum(out[r]) or f.get('immigrants')!=sum(inc[r]):raise ValueError('migration totals differ')
        else:final=pre
        for r,x in s['regions'].items():
            if sum(final[r])!=x['flows'][i]['closing']:raise ValueError('invalid closing cohort')
        values.append(final);pres.append(pre)
    return values,pres


def trace(w,region,period):
    if migration.enabled(w):return [x[region] for x in trace_all(w,period)[0]]
    state,i=_index(w,region,period)
    values=[state['initial'][:]]
    for f in state['flows'][:i]:values.append(transition(values[-1],f['deaths'],f['births']))
    return values


def _allocation(w,region,period,age,n,d):
    return make_allocation(w,key(w,region,period,'death-allocation',age),n,d)


def make_allocation(w,rng_key,n,d):
    s=w[FIELD]
    if s['allocation']==ALLOCATION:return Allocation(rng_key,n,d)
    if s['allocation']==NUMPY_ALLOCATION:
        import numpy as np
        from cohort_transition import NumpyAllocation
        if np.__version__!=s.get('allocation_version'):raise ValueError('numpy allocation version changed')
        if n>=10**9:raise ValueError('numpy cohort allocation limited to opening age cohorts below 10^9')
        return NumpyAllocation(rng_key,n,d,np)
    raise ValueError('invalid allocation strategy')


def person_at(w,region,period,age,rank):
    """Canonical anonymous identity conditional on age-specific death counts.

    Query order or detail count cannot alter the ledger. When migration is
    enabled, reverse the regional partition too. No named-actor linkage.
    """
    if type(age) is not int or not 0<=age<=MAX_AGE or type(rank) is not int:
        raise ValueError('invalid age/rank')
    if migration.enabled(w):return journey_at(w,region,period,age,rank)['identity']
    state,i=_index(w,region,period);ages=trace(w,region,period)
    if not 0<=rank<ages[-1][age]:raise ValueError('rank outside cohort')
    origin=w[FIELD]['origin']
    while i and age:
        row=state['flows'][i-1];prev_age=age-1
        allocation=_allocation(w,region,row['period'],prev_age,ages[i-1][prev_age],row['deaths'][prev_age])
        rank=allocation.select(rank,marked=False);age=prev_age;i-=1
    return dict(region=region,world_seed=w['seed'],ledger_origin=origin,
                origin_period=origin+i*4,origin_age=age,origin_rank=rank,
                source='birth' if i else 'initial',provenance='conditional_cohort_identity')


def journey_at(w,region,period,age,rank):
    """Read-only identity and all inter-regional movements in chronological order."""
    if type(age) is not int or not 0<=age<=MAX_AGE or type(rank) is not int:raise ValueError('invalid age/rank')
    return _journey(w,region,period,age,rank,trace_all(w,period))


def _journey(w,region,period,age,rank,history):
    s=w[FIELD];_,i=_index(w,region,period);values,pres=history
    if not 0<=rank<values[-1][region][age]:raise ValueError('rank outside cohort')
    end=dict(region=region,period=period,age=age,rank=rank);moves=[];origin=s['origin']
    while i:
        p=origin+i*4
        if migration.enabled(w) and p>s['migration']['origin']:
            src,rank=migration.reverse_rank(w,pres[i-1],migration.row_at(w,p),region,age,rank)
            if src!=region:moves.append(dict(period=p,age=age,origin=src,destination=region))
            region=src
        if age==0:break
        f=s['regions'][region]['flows'][i-1];age-=1
        rank=_allocation(w,region,p,age,values[i-1][region][age],f['deaths'][age]).select(rank,marked=False)
        i-=1
    identity=dict(region=region,world_seed=w['seed'],ledger_origin=origin,origin_period=origin+i*4,
                  origin_age=age,origin_rank=rank,source='birth' if i else 'initial',provenance='conditional_cohort_identity')
    return dict(end=end,identity=identity,moves=list(reversed(moves)),provenance='conditional_cohort_journey')


def migrant_at(w,period,src,dst,age,rank):
    flow=migration.row_at(w,period)
    history=trace_all(w,period);_,pres=history
    final_rank=migration.destination_rank(w,pres[-1],flow,src,dst,age,rank)
    data=_journey(w,dst,period,age,final_rank,history)
    if not data['moves'] or data['moves'][-1]!=dict(period=period,age=age,origin=src,destination=dst):
        raise ValueError('migration identity inconsistent')
    return data


class CohortHistoryView:
    """Reusable read-only replay for many queries at one completed period.

    Do not modify the supplied ledger while a view is in use (normal
    simulation appends rows only). No world-state cache or RNG mutation.
    """
    def __init__(self,w,period):
        self.w=w;self.period=period;self.history=trace_all(w,period)

    def journey(self,region,age,rank):
        if type(age) is not int or not 0<=age<=MAX_AGE or type(rank) is not int:
            raise ValueError('invalid age/rank')
        return _journey(self.w,region,self.period,age,rank,self.history)


def follow_at(w,region,period,age,rank,end_period):
    """Follow the same anonymous individual through committed later history."""
    if type(age) is not int or not 0<=age<=MAX_AGE or type(rank) is not int:raise ValueError('invalid age/rank')
    s=w[FIELD];_,first=_index(w,region,period);_,last=_index(w,region,end_period)
    if last<first:raise ValueError('follow target precedes observation')
    values,pres=trace_all(w,end_period)
    original=_journey(w,region,period,age,rank,(values[:first+1],pres[:first]))
    data=dict(start=original['end'],identity=original['identity'],target_period=end_period,moves=[],
              provenance='conditional_cohort_follow')
    for i in range(first,last):
        p=s['origin']+4*(i+1);row=s['regions'][region]['flows'][i]
        allocation=_allocation(w,region,p,age,values[i][region][age],row['deaths'][age])
        before=allocation.count_range(0,rank)
        if allocation.count_range(rank,rank+1):
            return dict(data,alive=False,end=dict(region=region,period=p,opening_age=age,death_rank=before))
        rank-=before;age+=1
        if migration.enabled(w) and p>s['migration']['origin']:
            dst,rank=migration.forward_rank(w,pres[i],migration.row_at(w,p),region,age,rank)
            if dst!=region:data['moves'].append(dict(period=p,age=age,origin=region,destination=dst))
            region=dst
    return dict(data,alive=True,end=dict(region=region,period=end_period,age=age,rank=rank))


def death_at(w,region,period,age,rank):
    """Identity of the rank-th death in one opening-age cohort."""
    if type(age) is not int or not 0<=age<=MAX_AGE or type(rank) is not int:
        raise ValueError('invalid age/rank')
    state,i=_index(w,region,period)
    if not i:raise ValueError('no deaths at origin')
    row=state['flows'][i-1];ages=trace(w,region,period-4)[-1]
    allocation=_allocation(w,region,period,age,ages[age],row['deaths'][age])
    slot=allocation.select(rank,marked=True)
    # Same allocation as person_at: deaths and surviving identities disjoint.
    return dict(region=region,period=period,opening_age=age,death_rank=rank,
                identity=person_at(w,region,period-4,age,slot),
                provenance='conditional_cohort_death')


def summary(w,region,period):
    state,i=_index(w,region,period);ages=trace(w,region,period)[-1]
    return dict(region=region,period=period,population=sum(ages),ages=ages,
                flow=state['flows'][i-1].copy() if i else None,
                provenance='authoritative_demographic_cohorts')


def audit(w,full=False):
    if not enabled(w):return
    s=w[FIELD];origin=s['origin']
    if (s['version']!=VERSION or s['sampler']!=SAMPLER or s['allocation'] not in (ALLOCATION,NUMPY_ALLOCATION)
        or not _runtime_matches(s['python']) or not w.get('pop_tracked')
        or origin%4 or not 0<=origin<=w['period']):
        raise ValueError('invalid demographic version/runtime')
    if s['allocation']==NUMPY_ALLOCATION:
        import numpy as np
        if np.__version__!=s.get('allocation_version'):raise ValueError('numpy allocation version changed')
    if set(s['regions'])!=set(w['regions']):raise ValueError('regions changed')
    migration.audit_config(w);latest=None;full_trace=None
    if migration.enabled(w):
        ms=s['migration']
        if ms['flows']:
            flow=ms['flows'][-1];latest=migration.matrices(ms,s['regions'],flow,MAX_AGE+1)
            out,inc,_,_=latest
            pre={r:[a+o-i for a,o,i in zip(x['ages'],out[r],inc[r])] for r,x in s['regions'].items()}
            migration.audit_flow(w,pre,flow)
        if full:full_trace=trace_all(w,w['period'])[0]
    for r,x in s['regions'].items():
        ages=x['ages'];initial=x['initial'];flows=x['flows']
        if (len(ages)!=MAX_AGE+1 or len(initial)!=len(ages)
            or any(type(n) is not int or n<0 for n in ages+initial)
            or len(flows)!=(w['period']-origin)//4 or sum(ages)!=w['regions'][r]['population']
            or not 0<=x['fertility']<=1 or not 0<=x['death_scale']<=250):
            raise ValueError('invalid cohort state')
        if not flows and ages!=initial:raise ValueError('initial cohorts differ')
        # Full replay checks every age and transition; normal checkpoints check
        # the latest row and exact total without resampling historical RNG.
        indices=range(len(flows)) if full else range(max(0,len(flows)-1),len(flows))
        opening=initial if full else None
        for i in indices:
            f=flows[i];d=f['deaths'];fixed=f['fixed_age']
            if (f['period']!=origin+4*(i+1) or f['opening']!=(flows[i-1]['closing'] if i else sum(initial))
                or len(d)!=MAX_AGE+1 or any(type(n) is not int or n<0 for n in d)
                or type(f['births']) is not int or f['births']<0
                or not 0<=sum(d)<=f['opening'] or f['closing']!=f['opening']-sum(d)+f['births']+f.get('immigrants',0)-f.get('emigrants',0)
                or (fixed is not None and (type(fixed) is not int or not 19<=fixed<=MAX_AGE))):
                raise ValueError('invalid demographic flow')
            material_active=material.enabled(w) and f['period']>w[material.FIELD]['origin']
            if material_active and f.get('food_shortage_bps')!=material.food_shortage_bps(w,r,f['period']):raise ValueError('demographic shortage exposure differs')
            if not material_active and 'food_shortage_bps' in f:raise ValueError('material pressure before activation')
            active=migration.enabled(w) and f['period']>s['migration']['origin']
            if active:
                if any(type(f.get(k)) is not int or f[k]<0 for k in ('immigrants','emigrants')):raise ValueError('invalid regional migration totals')
            elif 'immigrants' in f or 'emigrants' in f:raise ValueError('migration before activation')
            if full and not active:
                if fixed is not None and d!=[n if a+1>=fixed else 0 for a,n in enumerate(opening)]:
                    raise ValueError('fixed mortality inconsistent')
                opening=transition(opening,d,f['births'])
                if sum(opening)!=f['closing']:raise ValueError('closing count mismatch')
        if full_trace is not None:
            opening=full_trace[-1][r]
            if opening!=ages:raise ValueError('full migration replay differs')
        if flows:
            last=flows[-1];d=last['deaths'];pre=ages
            if latest is not None:
                out,inc,_,blocked=latest
                pre=[a+o-i for a,o,i in zip(ages,out[r],inc[r])]
                if (min(pre)<0 or any(o+b>n for o,b,n in zip(out[r],blocked[r],pre)) or last.get('emigrants')!=sum(out[r])
                    or last.get('immigrants')!=sum(inc[r])):raise ValueError('invalid latest migration counts')
            # Reverse the last count transition for cheap checks on each load.
            previous=[pre[a+1]+d[a] for a in range(MAX_AGE)]+[d[-1]]
            if (last['closing']!=sum(ages) or sum(previous)!=last['opening']
                or transition(previous,d,last['births'])!=pre or (full and opening!=ages)):
                raise ValueError('cohort ledger mismatch')
            fixed=last['fixed_age']
            if fixed is not None and any(n!= (previous[a] if a+1>=fixed else 0) for a,n in enumerate(d)):
                raise ValueError('fixed mortality inconsistent')
