"""Read-only probabilistic reconstruction, not a replacement population model.

Recorded totals remain authoritative. Anonymous regional identities are a
conditional sample under stated exchangeability/no-migration assumptions;
they do not identify existing detailed actors or change any causal event.
"""
import os
from deferred_probability import Allocation, sparse_binomial

VERSION=1
RATE=1e-6
FIELD='conditional_history'


def enabled(w):return FIELD in w


def configure(w):
    if enabled(w):raise ValueError('conditional history is already enabled')
    if w['period']%4 or w['phase']!='ready':raise ValueError('enable at a completed year boundary')
    if not w.get('pop_tracked') or os.environ.get('CIVCHAT_LEGACY_POP'):
        raise ValueError('requires tracked population accounting')
    w[FIELD]=dict(version=VERSION,origin=w['period'],rate=RATE,regions={
        r:dict(initial=reg['population'],flows=[],opportunities=[]) for r,reg in w['regions'].items()})
    audit(w)


def _key(w,region,period,kind):
    return [w['seed'],w[FIELD]['origin'],region,period,kind]


def record_opportunities(w):
    """Finish-season exposure, before annual population accounting; no LLM or log."""
    period=w['period']+1
    for r,reg in w['regions'].items():
        n=reg['population'];key=_key(w,r,period,'opportunity')
        w[FIELD]['regions'][r]['opportunities'].append(dict(period=period,exposure=n,count=sparse_binomial(n,w[FIELD]['rate'],key)))


def record_flow(w,r,opening,closing,births,deaths,adults):
    # Only net change is authoritative in the old model. This decomposition
    # keeps the exact net delta and bounds model-implied deaths by opening N.
    net=closing-opening
    d=min(opening,max(0,-net,round(opening*deaths/max(1,adults))))
    b=d+net
    if min(opening,closing,b,d)<0:raise ValueError('invalid population accounting')
    w[FIELD]['regions'][r]['flows'].append(dict(period=w['period']+1,opening=opening,closing=closing,
        births=b,deaths=d,sample_births=births,sample_deaths=deaths,sample_adults=adults))


def record_authoritative_flow(w,r,row):
    """Use actual aggregate birth/death counts rather than sample scaling."""
    w[FIELD]['regions'][r]['flows'].append(dict(row,model='demographic_cohorts'))


def _check_identity_model(w,period):
    # Age-blind allocations would contradict age-specific mortality/identity.
    if 'demographic_cohorts' in w and period>=w['demographic_cohorts']['origin']:
        raise ValueError('use cohort-detail; age-blind identity is unavailable after demographic cohort activation')


def _region(w,region):
    if not enabled(w):raise ValueError('conditional history not enabled')
    return w[FIELD]['regions'][region]


def _flow(w,region,period):
    origin=w[FIELD]['origin']
    if period<=origin or (period-origin)%4:raise ValueError('expected completed annual boundary')
    i=(period-origin)//4-1
    rows=_region(w,region)['flows']
    if i>=len(rows):raise ValueError('period not recorded')
    return rows[i]


def _death_allocation(w,region,row):
    return Allocation(_key(w,region,row['period'],'death'),row['opening'],row['deaths'])


def person_at(w,region,period,index):
    """Map a surviving anonymous rank back to its stable origin ID."""
    _check_identity_model(w,period)
    row=_region(w,region);origin=w[FIELD]['origin']
    if period<origin or (period-origin)%4:raise ValueError('expected annual boundary')
    population=row['initial'] if period==origin else _flow(w,region,period)['closing']
    if not 0<=index<population:raise ValueError('rank outside population')
    rank=index
    while period>origin:
        f=_flow(w,region,period);survivors=f['opening']-f['deaths']
        if rank>=survivors:
            return dict(world_seed=w['seed'],ledger_origin=origin,region=region,origin_period=period,origin_rank=rank-survivors,source='birth',provenance='conditional_reconstruction')
        rank=_death_allocation(w,region,f).select(rank,marked=False)
        period-=4
    return dict(world_seed=w['seed'],ledger_origin=origin,region=region,origin_period=origin,origin_rank=rank,source='initial',provenance='conditional_reconstruction')


def query(w,region,period,kind,start=None,stop=None):
    row=_region(w,region);origin=w[FIELD]['origin']
    meta=dict(region=region,period=period,kind=kind,provenance='conditional_reconstruction',model_version=VERSION)
    if kind=='person':
        if start is None or stop is not None:raise ValueError('person query requires --start-index only')
        return dict(meta,rank=start,identity=person_at(w,region,period,start))
    if kind=='death':
        _check_identity_model(w,period)
        f=_flow(w,region,period);allocation=_death_allocation(w,region,f);meta['flow']=f.copy()
    elif kind=='opportunity':
        i=period-origin-1
        if not 0<=i<len(row['opportunities']):raise ValueError('period not recorded')
        f=row['opportunities'][i]
        allocation=Allocation(_key(w,region,period,'opportunity'),f['exposure'],f['count'])
        meta.update(exposure=f['exposure'],rate=w[FIELD]['rate'],causal_effect=False,content=None)
    else:raise ValueError('unknown query kind')
    start=0 if start is None else start;stop=allocation.size if stop is None else stop
    if kind=='opportunity' and 'activated' in f:
        records=w['causal_opportunities']['records']
        selected=[records[k] for k in f['activated'] if start<=records[k]['slot']<stop]
        meta.update(activated_ids=[r['id'] for r in selected],activated_count=len(selected),
                    nonzero_count=sum(r['delta']!=0 for r in selected),causal_effect=any(r['delta']!=0 for r in selected))
    return dict(meta,event_key=allocation.key,size=allocation.size,total=allocation.count,start=start,stop=stop,count=allocation.count_range(start,stop))


def audit(w,full=False):
    if not enabled(w):return
    s=w[FIELD];origin=s['origin']
    if s['version']!=VERSION or s['rate']!=RATE or origin%4 or not 0<=origin<=w['period']:
        raise ValueError('invalid conditional history configuration')
    assert set(s['regions'])==set(w['regions'])
    p=w['period']
    for r,row in s['regions'].items():
        flows=row['flows'];opps=row['opportunities']
        assert len(flows)==(p-origin)//4 and len(opps)==p-origin
        assert (flows[-1]['closing'] if flows else row['initial'])==w['regions'][r]['population']
        for i in (range(len(flows)) if full else range(max(0,len(flows)-1),len(flows))):
            f=flows[i]
            assert f['period']==origin+4*(i+1) and f['opening']==(flows[i-1]['closing'] if i else row['initial'])
            assert 0<=f['deaths']<=f['opening'] and f['births']>=0 and f['opening']-f['deaths']+f['births']+f.get('immigrants',0)-f.get('emigrants',0)==f['closing']
            dem=w.get('demographic_cohorts')
            if dem and f['period']>dem['origin']:
                expected=dem['regions'][r]['flows'][(f['period']-dem['origin'])//4-1]
                assert f.get('model')=='demographic_cohorts' and f['births']==expected['births'] and f['deaths']==sum(expected['deaths']) and f['closing']==expected['closing'] and f.get('immigrants',0)==expected.get('immigrants',0) and f.get('emigrants',0)==expected.get('emigrants',0)
        for i in (range(len(opps)) if full else range(max(0,len(opps)-1),len(opps))):
            o=opps[i]
            expected=flows[i//4-1]['closing'] if i//4 else row['initial']
            assert o['period']==origin+i+1 and o['exposure']==expected and 0<=o['count']<=o['exposure']
