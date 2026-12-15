"""Opt-in macro political history for the three explicitly represented governments.

The other regional aggregates are not sovereign states. Military conflict is an
abstract fiscal/transport state, not a model of combat or casualties.
"""
from collections import defaultdict
from itertools import combinations
from heapq import heappop, heappush
import math
import diplomacy

VERSION=1
GOVERNMENTS={'リュセ':'11','ネルヴァ':'12','オルシア':'13'}
STATES=('peace','dispute','war','truce')

def enabled(w):return w.get('political_history',{}).get('version')==VERSION

def unit(x):return min(1.,max(0.,x))
def region(w,site):
    row=w['sites'][site];return row['region'] if isinstance(row,dict) else row

def pair(a,b):return '|'.join(sorted((a,b)))
def route_key(t):return pair(t['a'],t['b'])

def configure(w):
    if enabled(w):return
    w['political_history']=dict(version=VERSION,governments={r:dict(actor=k,legitimacy=.65,epoch=0,pressure_seasons=0,civic=[],last_change=-99) for r,k in GOVERNMENTS.items()},
        relations={pair(x,y):dict(state='peace',tension=.20,since=w['period'],expenditure=0) for x,y in combinations(GOVERNMENTS,2)},
        infrastructure={route_key(t):1. for t in w['routes']},effective_routes=[],mail={},last_period=None)
    transport_view(w)

def routes(w):return w['political_history']['effective_routes'] if enabled(w) else w['routes']

def transport_view(w):
    s=w['political_history'];out=[];adj=defaultdict(list)
    for t in w['routes']:
        a,b=t['a'],t['b'];condition=s['infrastructure'][route_key(t)]
        rel=s['relations'].get(pair(region(w,a),region(w,b)),{})
        status=rel.get('state','peace');factor={'peace':1.,'dispute':.70,'war':.20,'truce':.85}[status]
        capacity=condition*factor
        row=dict(t,days=t['days']/max(.2,capacity),fare=round(t['fare']/max(.35,capacity),2),capacity_factor=capacity,political_state=status)
        if status=='war':row['communication']='郵便停止'
        out.append(row)
        if '郵便あり' in row['communication']:
            adj[a].append((b,row['days']));adj[b].append((a,row['days']))
    s['effective_routes']=out
    # Shortest postal paths on the current graph. No per-agent graph traversal.
    mail={}
    for origin in sorted(w['sites']):
        dist={origin:0.};heap=[(0.,origin)]
        while heap:
            d,a=heappop(heap)
            if d!=dist[a]:continue
            for b,days in adj[a]:
                nd=d+days
                if nd<dist.get(b,math.inf):dist[b]=nd;heappush(heap,(nd,b))
        mail[origin]={dst:max(100,round(20*d)) for dst,d in dist.items() if dst!=origin}
    s['mail']=mail

def postal_price(w,a,b):
    if not enabled(w):return 100
    return w['political_history']['mail'].get(a,{}).get(b)

def start(w,api):
    """Spend from existing public accounts; determine next season's transport."""
    s=w['political_history'];p=w['period']+1
    for row in s['governments'].values():row['civic']=[]
    for key,rel in s['relations'].items():
        if rel['state']!='war':continue
        for r in key.split('|'):
            k=GOVERNMENTS[r];n=min(2000,api.amount(w,k)//100)
            if n and api.pay(w,k,api.BG,n,'外交紛争公費'):
                rel['expenditure']+=n
                api.log(w,'political_conflict_expenditure',region=r,relation=key,cents=n)
    for t in w['routes']:
        key=route_key(t);regions={region(w,t['a']),region(w,t['b'])}
        rel=s['relations'].get(pair(region(w,t['a']),region(w,t['b'])),{})
        old=s['infrastructure'][key]
        # Abstract degradation/repair of transport service, no tactical model.
        value=max(.35,old-(.05 if rel.get('state')=='war' else .005)) if regions & GOVERNMENTS.keys() else old
        paid=0
        if rel.get('state')!='war' and value<.98:
            for r in sorted(regions & GOVERNMENTS.keys()):
                k=GOVERNMENTS[r];n=min(500,api.amount(w,k)//200)
                if n and api.pay(w,k,api.BG,n,'交通維持公費'):paid+=n
            value=min(1.,value+.04*min(1.,paid/500))
        s['infrastructure'][key]=round(value,6)
        if paid or abs(old-value)>=.02:api.log(w,'transport_condition_changed',route=key,before=old,after=value,cents=paid)
    transport_view(w);s['last_period']=p

def civic_activity(w,k):
    a=w['actors'][k]
    row=w['political_history']['governments'].get(a['market'])
    if row is not None and a['type']=='person' and k not in row['civic']:row['civic'].append(k)

def civic_opportunity(w,k,api):
    a=w['actors'][k]
    if a.get('market') not in GOVERNMENTS:return False
    grievance=max(min(1.,a.get('dissatisfaction',0)/8),float(bool(a.get('arrears'))))
    return grievance>0 and api.rng(w,f'political-participation:{w["period"]}:{k}').random()<.35*grievance

def evidence(w,api):
    s=w['political_history'];res={};by_region=defaultdict(list);members=defaultdict(set)
    for k,a in w['actors'].items():
        if a['type']=='person' and api.live(a):by_region[a.get('market')].append(k)
    for g in w.get('institutions',{}).values():
        if g.get('status','active')=='active' and g.get('practice') in ('civic','negotiation'):
            members[region(w,g['site'])].update(g['members'])
    for r,row in s['governments'].items():
        people=by_region[r]
        n=len(people);poor=sum(bool(w['actors'][k].get('arrears',0)) or api.amount(w,k)<500 for k in people)
        history=w.get('market_history',[]);m=history[-1].get(r,{}) if history else {}
        food=m.get('real_flows',{}).get('food',{});consumed=food.get('consumed',0);unmet=food.get('unmet',0)
        shortage=unmet/max(1,unmet+consumed)
        groups=members[r]
        # Civic work is observed; opposition additionally requires material grievance
        # or dissatisfaction. Neither an election nor a protest is inferred from poverty alone.
        opposition=sorted(k for k in (set(row['civic'])|groups)&set(people) if w['actors'][k].get('dissatisfaction',0)>=3 or w['actors'][k].get('arrears',0))
        flows=w.get('season_trade_flows',[]);imports=sum(x.get('realized',x['volume']) for x in flows if x['destination']==r)
        res[r]=dict(adults=n,arrears_or_low_cash=poor,food_shortfall=shortage,opposition=opposition,civic=len(set(row['civic'])&set(people)),imports=imports)
    return res

def transition(w,api,key,rel,state,reason,**extra):
    prior=rel['state'];rel.update(state=state,since=w['period']+1)
    api.log(w,'diplomatic_transition',relation=key,before=prior,after=state,reason=reason,tension=rel['tension'],**extra)

def finish(w,api):
    """Use completed seasonal economic/participation evidence; no global script."""
    s=w['political_history'];p=w['period']+1;observed=evidence(w,api)
    for r,ev in observed.items():
        row=s['governments'][r];n=ev['adults'];poverty=ev['arrears_or_low_cash']/max(1,n);mobilized=len(ev['opposition'])/max(1,n)
        pressure=unit(.55*poverty+.45*ev['food_shortfall'])
        before=row['legitimacy'];row['legitimacy']=unit(.78*before+.22*(1-pressure))
        row['pressure_seasons']=row['pressure_seasons']+1 if pressure>=.35 and mobilized>=.10 else 0
        current=w['policies'][r];threshold=row['pressure_seasons']
        if n and p-row['last_change']>=8 and threshold>=3 and row['legitimacy']<.60:
            rgen=api.rng(w,f'political-change:{p}:{r}')
            # Local opposition votes between existing institutional decision methods.
            # Interests can favor centralized authority, majority or dual checks.
            votes=defaultdict(int)
            for k in ev['opposition']:
                a=w['actors'][k];prefs=a['preferences']
                scores={'majority':a.get('solidarity',.5),'dual':prefs.get('social',.5),'crown':a.get('life',{}).get('values',{}).get('security',.5)}
                choices=[x for x in scores if x!=current];chosen=max(choices,key=lambda x:(scores[x]+rgen.uniform(0,.15),x));votes[chosen]+=1
            if votes and rgen.random()<min(.65,mobilized+pressure*.25):
                target=max(votes,key=lambda x:(votes[x],x))
                # A replacement is distinguished from a negotiated reform by
                # sustained broad opposition and severe loss of legitimacy.
                kind='political_revolution' if threshold>=6 and mobilized>=.25 and row['legitimacy']<.40 else 'political_reform'
                if kind=='political_revolution':row['epoch']+=1
                w['policies'][r]=target;row['last_change']=p;row['pressure_seasons']=0
                api.log(w,kind,region=r,government=row['actor'],before=current,after=target,epoch=row['epoch'],supporters=ev['opposition'],votes=dict(votes),legitimacy=row['legitimacy'])
        api.log(w,'political_region_summary',region=r,rule=w['policies'][r],legitimacy=row['legitimacy'],pressure=pressure,mobilized=len(ev['opposition']),adults=n,civic=ev['civic'],food_shortfall=ev['food_shortfall'],low_cash_or_arrears=ev['arrears_or_low_cash'])
    for key,rel in s['relations'].items():
        a,b=key.split('|');ea,eb=observed[a],observed[b];duration=p-rel['since']
        flow=sum(t.get('realized',t['volume']) for t in w.get('season_trade_flows',[]) if pair(t['origin'],t['destination'])==key)
        # Unmet demand and disagreement over access raise tension; mutually
        # sustained exchange reduces it. No assertion about real-world causality.
        shortage=max(ea['food_shortfall'],eb['food_shortfall'])
        disparity=abs(ea['food_shortfall']-eb['food_shortfall'])
        trade=flow/max(1,sum(w['markets'].get(r,{}).get('capacity',0) for r in (a,b)))
        domestic=max(1-s['governments'][r]['legitimacy'] for r in (a,b))
        target=unit(.18+.32*shortage+.25*disparity+.20*domestic-min(.30,trade*3))
        draw=api.rng(w,f'diplomatic:{p}:{key}')
        rel['tension']=unit(.8*rel['tension']+.2*target+draw.uniform(-.035,.035))
        status=rel['state'];t=rel['tension']
        if diplomacy.active(w):
            diplomacy.decide(w,api,key,rel,observed,transition)
            t=rel['tension']
        elif status=='peace' and t>.42 and draw.random()<.25:transition(w,api,key,rel,'dispute','access_and_domestic_pressure',trade=flow)
        elif status=='dispute' and duration>=3:
            if t>.57 and draw.random()<.12:transition(w,api,key,rel,'war','sustained_dispute',trade=flow)
            elif t<.40 and draw.random()<.40:transition(w,api,key,rel,'peace','tension_deescalation',trade=flow)
        elif status=='war' and duration>=4 and draw.random()<min(.70,.10+.06*duration+.2*shortage):transition(w,api,key,rel,'truce','conflict_duration_and_supply_pressure',trade=flow)
        elif status=='truce' and duration>=4:
            transition(w,api,key,rel,'peace' if t<.52 else 'dispute','truce_review',trade=flow)
        api.log(w,'diplomatic_summary',relation=key,state=rel['state'],tension=t,trade=flow,expenditure=rel['expenditure'])


def audit(w):
    if 'political_history' not in w:return
    diplomacy.audit(w)
    if not enabled(w):raise ValueError('unknown political history version')
    s=w['political_history']
    assert set(s['governments'])==set(GOVERNMENTS)
    assert all(0<=g['legitimacy']<=1 and g['actor']==GOVERNMENTS[r] for r,g in s['governments'].items())
    assert all(0<=v<=1 for v in s['infrastructure'].values())
    assert all(r['state'] in STATES and 0<=r['tension']<=1 and r['expenditure']>=0 for r in s['relations'].values())
