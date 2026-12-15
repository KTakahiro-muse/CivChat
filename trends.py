"""Local observed contacts support group-origin innovation, never omniscient trends."""
from collections import defaultdict
def record(w,a,b,kind):
    if a==b or w['actors'][a]['location']!=w['actors'][b]['location']:return
    for k,j in ((a,b),(b,a)):
        rows=w['actors'][k].setdefault('observed_contacts',[])
        rows.append(dict(period=w['period'],peer=j,activity=kind))
        w['actors'][k]['observed_contacts']=[x for x in rows if x['period']>=w['period']-1][-32:]
def signals(w,k):
    a=w['actors'][k];groups=defaultdict(set)
    for x in a.get('observed_contacts',[]):
        if x['period']>=w['period']-1:groups[x['activity']].add(x['peer'])
    return [dict(activity=kind,distinct_peers=len(js),peers=[dict(id=j,occupation=w['actors'][j].get('occupation') or w['actors'][j]['name']) for j in sorted(js)[:6]]) for kind,js in sorted(groups.items()) if len(js)>=2]
def context(w,k):
    a=w['actors'][k]
    return dict(actor_type=a['type'],observed_patterns=signals(w,k),
      known_contacts=[dict(id=j,occupation=w['actors'][j].get('occupation') or w['actors'][j]['name'],relationship=w['ties'][k+':'+j]['kind']) for j in list(dict.fromkeys(x['peer'] for x in a.get('observed_contacts',[])[-8:])) if k+':'+j in w['ties']])
def trigger(w,k,rng):
    a=w['actors'][k]
    if a.get('last_collective_request',-99)>=w['period']-3:return False
    patterns=signals(w,k)
    strong=any(x['distinct_peers']>=3 for x in patterns)
    if not strong:return False
    # A locally observed repeated practice can invite a collective proposal.
    return rng(w,f'collective-novelty:{w["period"]}:{k}').random()<(.16 if a['type']=='organization' else .08)
