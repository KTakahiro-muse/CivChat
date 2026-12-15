"""Opt-in natural-law experiment and separate, local epistemic state."""
from collections import Counter
import re

INSTRUCTION=('law_perception は本人が発案時点で知る寿命の情報・仮説。'
             'observed は局所的経験に基づく不確実な推測であり自然法則の正解ではない。'
             '必要なら schema 2 の条件に perceived_remaining_years または mortality_confidence を使用可。'
             '未知の場合、残存寿命の条件は成立しない。制度改革や価値観の方向は指定しない。')
FIELDS=('perceived_remaining_years','mortality_confidence')
MAX_OBSERVATIONS=12

def enabled(w):
    return 'world_laws' in w

def parse(token):
    if token=='ordinary':return {'type':'ordinary'}
    if isinstance(token,str) and re.fullmatch(r'fixed:[0-9]{1,3}',token):
        age=int(token.split(':')[1])
        if 19<=age<=150:return {'type':'fixed','age':age}
    raise ValueError('mortality law must be ordinary or fixed:19..150')

def configure(w,token,knowledge='public',credit_response=False):
    law=parse(token)
    if knowledge not in ('public','observed') or type(credit_response) is not bool:
        raise ValueError('invalid law perception policy')
    if enabled(w):raise ValueError('world law already configured; changing laws twice is not supported')
    w['world_laws']={'version':1,'activation_period':w['period'],'mortality':law,
                     'knowledge':knowledge,'credit_response':credit_response}
    return w['world_laws']

def audit(w):
    if not enabled(w):return
    cfg=w['world_laws']
    if not isinstance(cfg,dict) or set(cfg)!={'version','activation_period','mortality','knowledge','credit_response'} or type(cfg['version']) is not int or cfg['version']!=1:
        raise ValueError('unknown world-law configuration')
    law=cfg['mortality']
    if not isinstance(law,dict) or law.get('type') not in ('ordinary','fixed'):
        raise ValueError('unknown mortality law')
    if law['type']=='fixed':
        if type(law.get('age')) is not int or not 19<=law['age']<=150 or set(law)!={'type','age'}:raise ValueError('invalid fixed age')
    elif set(law)!={'type'}:raise ValueError('invalid ordinary law')
    if cfg['knowledge'] not in ('public','observed') or type(cfg['credit_response']) is not bool or type(cfg['activation_period']) is not int or not 0<=cfg['activation_period']<=w['period']:
        raise ValueError('invalid law perception policy')

def fixed_age(w):
    law=w.get('world_laws',{}).get('mortality',{})
    return law.get('age') if law.get('type')=='fixed' else None

def observe_death(w,api,k,event):
    """Only local existing contacts observe age, not a hidden global law."""
    cfg=w.get('world_laws')
    if not cfg or cfg['knowledge']!='observed':return
    a=w['actors'][k]
    for peer in w.get('neighbors',{}).get(k,()):
        if peer==k:continue
        b=w['actors'].get(peer)
        if not b or not api.live(b) or b['location']!=a['location']:continue
        rows=b.setdefault('mortality_observations',[])
        rows.append({'event':event['id'],'period':event['period'],'age':a['age'],'witness':peer})
        if len(rows)>MAX_OBSERVATIONS:del rows[:-MAX_OBSERVATIONS]

def contact(w,api,k,j):
    """Exchange one previously unseen report on an accepted contact."""
    cfg=w.get('world_laws')
    if not cfg or cfg['knowledge']!='observed':return
    src=w['actors'][k].get('mortality_observations',[])
    if not src:return
    dst=w['actors'][j].get('mortality_observations',[])
    seen={x['event'] for x in dst}
    candidate=next((x for x in reversed(src) if x['event'] not in seen),None)
    if candidate is None:return
    trust=w['ties'].get(j+':'+k,{}).get('trust',0)
    if api.rng(w,f"law-report:v1:{w['period']}:{k}:{j}:{candidate['event']}").random()>=.25*trust:return
    dst=w['actors'][j].setdefault('mortality_observations',[])
    dst.append({**candidate,'via':k})
    if len(dst)>MAX_OBSERVATIONS:del dst[:-MAX_OBSERVATIONS]
    api.log(w,'mortality_report_transmitted',actor=k,peer=j,evidence=candidate['event'],age=candidate['age'])


def perception(w,k):
    cfg=w.get('world_laws')
    if not cfg:return None
    a=w['actors'][k];age=None;confidence=0.
    rows=a.get('mortality_observations',[])
    if cfg['knowledge']=='public':
        age=fixed_age(w)
        confidence=1. if age is not None else 0.
    elif rows:
        counts=Counter(x['age'] for x in rows)
        candidate,n=counts.most_common(1)[0]
        # A tentative hypothesis after repeated agreement. Not a mortality estimator.
        if n>=3 and n/len(rows)>=.75:
            age=candidate;confidence=min(.9,n/(len(rows)+2))
    out={'basis':cfg['knowledge'],'hypothesized_age':age,'confidence':confidence,
         'observations':[dict(x) for x in rows]}
    if age is not None and a.get('type')=='person':
        out['perceived_remaining_years']=max(0,age-a['age'])
    return out

def read(w,k,field):
    view=perception(w,k)
    if view is None:return None
    if field=='mortality_confidence':return view['confidence']
    return view.get('perceived_remaining_years')

def death_boundary(period,age,threshold):
    # Age increments at end of each four-season year. Over-age subjects
    # of a newly introduced law encounter the first annual boundary.
    return period+(4-period%4)+4*max(0,threshold-age-1)

def credit_allows(w,api,lender,borrower,term,kind):
    """Optional behavioral hypothesis, not a physical contract restriction."""
    cfg=w.get('world_laws',{})
    if not cfg.get('credit_response'):return True
    b=w['actors'][borrower]
    if b.get('type')!='person':return True
    view=perception(w,lender)
    threshold=view['hypothesized_age']
    if threshold is None:return True
    p=w['period'];due=p+1+term
    # Settlement occurs at the start of the due season; death at its end.
    if due<=death_boundary(p,b['age'],threshold):return True
    a=w['actors'][lender]
    security=a.get('life',{}).get('values',{}).get('security',.5)
    distrust=1-w['ties'].get(lender+':'+borrower,{}).get('trust',.5)
    risk=min(.95,max(0.,view['confidence']*(.2+.5*security+.3*distrust)))
    draw=api.rng(w,f'law-credit:v1:{p}:{lender}:{borrower}:{kind}:{term}').random()
    accepted=draw>=risk
    api.log(w,'contract_horizon_assessed',actor=lender,peer=borrower,category=kind,
            due=due,hypothesized_age=threshold,confidence=view['confidence'],
            refusal_probability=risk,accepted=accepted)
    return accepted
