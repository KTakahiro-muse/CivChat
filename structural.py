"""Bounded decision criteria, created by experience or versioned rules.
Shared schema; meanings optional. No direct ledger or physics mutations.
"""
from hashlib import sha256
import math
def enabled(w):return w.get('adaptive_version',0)>=1
def state(w):
    try:return w['decision_structure']
    except KeyError:return w.setdefault('decision_structure',{'definitions':{},'actors':{},'history':[]})
def validate(ef):
    import engine
    if set(ef)!={'op','key','activity','weight','initial','label'}:raise ValueError('criterion fields')
    if not isinstance(ef['key'],str) or not ef['key'] or len(ef['key'])>160 or not isinstance(ef['label'],str):raise ValueError('criterion key/label')
    if ef['activity'] not in engine.LIB or ef['activity']=='production':raise ValueError('criterion activity')
    if not all(type(ef[k]) in (int,float) and math.isfinite(ef[k]) for k in ('weight','initial')) or not -1<=ef['weight']<=1 or not 0<=ef['initial']<=1:raise ValueError('criterion bounds')
    return True
def adopt(w,api,k,ef,origin):
    if not enabled(w) or not api.live(w['actors'][k]):return 0
    validate(ef);s=state(w);key=ef['key']
    spec={field:ef[field] for field in ('activity','weight','initial','label')}
    if key in s['definitions'] and any(s['definitions'][key][f]!=v for f,v in spec.items()):return 0
    s['definitions'].setdefault(key,{**spec,'origin':origin,'period':w['period']+1})
    values=s['actors'].setdefault(k,{})
    if key in values or len(values)>=24:return 0
    values[key]=ef['initial']
    api.log(w,'criterion_adopted',actor=k,criterion=key,origin=origin)
    return 1
def ordinary(w,api,k,key,activity,confidence,stance):
    if not enabled(w) or activity=='production':return
    adopt(w,api,k,dict(op='define_criterion',key=key,activity=activity,weight=.5,initial=.5,label=''), 'experience')
    s=state(w)
    if key in s['actors'].get(k,{}):s['actors'][k][key]=api.clamp(.5+.5*confidence*stance)
def bias(w,k,activity):
    if not enabled(w):return 0.
    s=state(w);v=s['actors'].get(k,{})
    return max(-.18,min(.18,sum(.16*s['definitions'][key]['weight']*(2*x-1) for key,x in v.items() if s['definitions'][key]['activity']==activity)))
def observe(w,api,k,activity,reward):
    if not enabled(w):return
    s=state(w);v=s['actors'].get(k,{})
    for key,x in list(v.items()):
        if s['definitions'][key]['activity']==activity:
            # A repeated contrary experience may undermine a previously adopted criterion.
            v[key]=api.clamp(x+.075*(reward-x))
def contact(w,api,k,j):
    if not enabled(w):return
    s=state(w)
    for a,b in ((k,j),(j,k)):
        source=s['actors'].get(b,{})
        if not source:continue
        r=api.rng(w,api.stream_key(w,'criteria-contact',a,b))
        key=r.choice(sorted(source));value=source[key];d=s['definitions'][key]
        trust=w['ties'].get(a+':'+b,{}).get('trust',0)
        if r.random()>=.17*trust:continue
        if key not in s['actors'].get(a,{}):
            if adopt(w,api,a,dict(op='define_criterion',key=key,**{f:d[f] for f in ('activity','weight','initial','label')}),'contact:'+b):
                s['actors'][a][key]=.5+(value-.5)*trust
        else:
            x=s['actors'][a][key];s['actors'][a][key]=api.clamp(x+.1*trust*(value-x))
def season(w,api):
    if not enabled(w):return
    s=state(w)
    for k,v in list(s['actors'].items()):
        if not api.live(w['actors'][k]):continue
        for key,x in list(v.items()):
            v[key]=.5+(x-.5)*.98
    s['history'].append(dict(period=w['period']+1,definitions=len(s['definitions']),adoptions=sum(map(len,s['actors'].values()))))
def audit(w):
    if not enabled(w):return
    s=state(w)
    for k,v in s['actors'].items():
        assert k in w['actors'] and len(v)<=24 and all(key in s['definitions'] and math.isfinite(x) and 0<=x<=1 for key,x in v.items())
def adjust_value(w,api,k,field,delta):
    if not enabled(w):return 0
    v=w['actors'][k].get('life',{}).get('values',{})
    if field not in v:return 0
    old=v[field];v[field]=api.clamp(old+delta)
    return abs(old-v[field])
