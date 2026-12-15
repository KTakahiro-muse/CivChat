"""Ten-year alternating experiments and a mandatory annual review checkpoint."""
from copy import deepcopy
from collections import Counter
import civil_life
import emotions
def configure(w,phase='alternating',*,require_review=True):
    if phase not in ('alternating','off','on'):raise ValueError('invalid phase')
    if w['period']%4:raise ValueError('phase changes require a year boundary')
    w['civil_life_version']=1
    w['development_cycle']=dict(origin=w['period'],phase=phase,block_seasons=40,require_review=require_review,reviews={},annual={})
def ensure(w):
    if w['period']>=56 and 'development_cycle' not in w:configure(w)
def phase(w):
    d=w.get('development_cycle')
    if not d:return 'off' if w.get('period',0)>=56 else 'on'
    if d['phase']!='alternating':return d['phase']
    return 'off' if (w['period']-d['origin'])//d['block_seasons']%2==0 else 'on'
def due(w):
    d=w.get('development_cycle')
    return bool(d and d['require_review'] and w['period']%4==0 and w['period']>d['origin'] and str(w['period']) not in d['reviews'])
def annual(w,api,refresh=False):
    d=w['development_cycle'];y=w['period']//4
    lab=w.get('mining_lab',{});tech=lab.get('tech',{})
    import mining_lab
    ceilings={x['id']:x['ceiling'] for x in mining_lab.AXES}
    if w.get('early_mining_version'):ceilings={} # no hard physical stage caps on early apparatus research
    flags=[dict(kind='technology_near_ceiling',axis=k,level=v,ceiling=ceilings[k]) for k,v in tech.items() if k in ceilings and v>=ceilings[k]*.8]
    trials=[x for x in lab.get('trials',[]) if w['period']-3<=x['period']<=w['period']]
    previous=[x for x in lab.get('trials',[]) if w['period']-7<=x['period']<=w['period']-4]
    if tech and len(trials)<=len(previous) and not any(x['success'] and x['period']>w['period']-4 for x in lab.get('upgrades',[])):flags.append(dict(kind='mining_stagnation',trials=len(trials),prior=len(previous)))
    rows=[dict(id=i['id'],name=i['name'],origin=i['actor'],members=len(i.get('state',{}).get('members',[])),attempts=i.get('state',{}).get('attempts',0),successes=i.get('state',{}).get('successes',0)) for i in w.get('innovations',[]) if i['status']=='implemented']
    prior=d['annual'].get(str(w['period']-4),{});old={i['id']:i for i in prior.get('innovation_effects',[])}
    for i in rows:
        for k in ('attempts','successes','members'):i[k+'_delta']=i[k]-old.get(i['id'],{}).get(k,0)
    # Record the first baseline as cumulative, not invented yearly changes.
    if not prior:
        for i in rows:
            for k in ('attempts','successes','members'):i[k+'_delta']=None
    packet=dict(period=w['period'],year=y,phase=phase_at(w,w['period']-1),events=deepcopy(w['annual_counts'].get(str(y),{})),life=(d["annual"][str(w["period"])]["life"] if refresh else civil_life.annual(w,api)),innovation_effects=rows,flags=flags,mining=dict(trials=len(trials),observed=sum(x['status']=='observed' for x in trials),cost_sol=sum(x.get('cost',0) for x in trials),hours=sum(x.get('hours',0)+x.get('preparation_hours',0) for x in trials),tech=deepcopy(tech),protocols=dict(Counter(x['protocol'] for x in trials))))
    packet['events']['novelty_request']=sum(w['period']-3<=q['period']<=w['period'] for q in w['requests'])
    if emotions.enabled(w):packet['affect']=emotions.summary(w,w['period'],api,span=4)
    flows=w.get('background_flows',{});packet['background_flows']={direction:sum(flows.get(str(p),{}).get(direction,0) for p in range(w['period']-3,w['period']+1)) for direction in ('in','out')}
    history=w.get('market_history',[])[-4:];packet['market_annual']={key:sum(m.get(key,0) for row in history for m in row.values()) for key in ('output','spent','earnings','imports','exports')}
    packet['background_unfunded_cents']=sum(m.get('background_purchases',{}).get('unfunded',0) for row in history for m in row.values())
    packet['real_economy']={key:sum(g.get(key,0) for row in history for m in row.values() for g in m.get('real_flows',{}).values()) for key in ('production','consumed','unmet','other_use','loss')}
    packet['research_funding']={'cents':sum(x['cents'] for x in lab.get('funding',[]) if w['period']-3<=x['period']<=w['period']),'balance_cents':w.get('money',{}).get('research:09',0),'projects':deepcopy(lab.get('projects',{}))}
    packet['causal_outcomes']={i['id']:deepcopy(i.get('state',{}).get('outcomes',{})) for i in w.get('innovations',[]) if i.get('schema')==2}
    if w.get('social_dynamics_version'):
        import phenomena
        state=phenomena.state(w)
        packet['phenomena']={**phenomena.summary(w),'largest_ever':max((q['peak_members'] for q in state['items'].values()),default=0),
                              'surged':packet['events'].get('phenomenon_surge',0),'collapsed':packet['events'].get('phenomenon_collapse',0),
                              'revived':packet['events'].get('phenomenon_revived',0)}
        # Review evidence for the next engine iteration. Not automatic promotion:
        # registered, attempted, achieved and adopted are different observables.
        packet['generalization_candidates']=[dict(id=x['id'],name=x['name'],actor=x['actor'],module=x.get('module'),
             attempts=x.get('state',{}).get('attempts',0),successes=x.get('state',{}).get('successes',0),
             members=len(x.get('state',{}).get('members',[])),outcomes=x.get('state',{}).get('outcomes',{}))
             for x in w.get('innovations',[]) if x.get('status')=='implemented' and x.get('state',{}).get('attempts',0)>0]
        packet['institutions']={'active':sum(g.get('status','active')=='active' for g in w.get('institutions',{}).values()),'ordinary':sum(g.get('origin')=='ordinary' for g in w.get('institutions',{}).values()),'dissolved':sum(g.get('status')=='dissolved' for g in w.get('institutions',{}).values()),'merged':sum(g.get('status')=='merged' for g in w.get('institutions',{}).values())}
    if w.get('adaptive_version'):
        import structural
        packet['decision_structure']=deepcopy(structural.state(w)['history'][-1] if structural.state(w)['history'] else {})
        packet['innovation_timing']={status:sum(q['status']==status and w['period']-3<=q['period']<=w['period'] for q in w['requests']) for status in ('held','ready_semantic','pending','innovation','expired_uninterpreted')}
    if w.get('emergence_version'):
        packet['mechanism_stats']=deepcopy(w.get('mechanism_stats',{}))
        packet['recorded_only']=[dict(id=i['id'],name=i['name'],reason=i['record_reason']) for i in w.get('innovations',[]) if i['status']=='recorded_only' and w['period']-3<=i['period']<=w['period']]
    d['annual'][str(w['period'])]=packet
    return packet
def phase_at(w,p):
    d=w['development_cycle']
    return d['phase'] if d['phase']!='alternating' else ('off' if (p-d['origin'])//d['block_seasons']%2==0 else 'on')
def review(w,row):
    if not due(w):raise ValueError('no annual review due')
    if row.get('period')!=w['period'] or not isinstance(row.get('expert'),str) or not row['expert'].strip() or not isinstance(row.get('findings'),list) or not row['findings'] or not all(isinstance(x,str) and x.strip() for x in row['findings']) or not isinstance(row.get('changes'),list):raise ValueError('review requires period, expert, findings, changes')
    if w.get('request') or any(i['status']=='awaiting_engine' for i in w.get('innovations',[])):raise ValueError('finish pending innovations before review')
    import engine
    if w.get('reports') and 'actors' in w:
        packet=annual(w,engine,refresh=True)
        w['reports'][-1]['annual_review_packet']=deepcopy(packet)
    w['development_cycle']['reviews'][str(w['period'])]=deepcopy(row)
