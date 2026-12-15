"""Sparse genius disposition, with domain-specific experience and innovation opportunities."""
RATE=.005
def initialize(w,living,rng):
    for k in living:
        a=w['actors'][k]
        if a['type']!='person' or 'genius' in a:continue
        if k in ('01','02'):
            a['genius']=True;a['genius_domain']='research' if k=='01' else 'work'
        else:
            a['genius']=rng(w,'genius-disposition:'+k).random()<RATE
            if a['genius']:a['genius_domain']=max(a['skills'],key=a['skills'].get)
def trigger(w,k):
    a=w['actors'][k]
    if not a.get('genius') or w['money'][k]<200 or a.get('arrears',0):return False
    if a.get('last_genius_request',-99)>=w['period']-1:return False
    # A concrete experience, not a randomly assigned brilliant idea.
    return bool(a.get('evidence') or any(m.get('reward',0)>=.7 or m.get('reward',0)<.4 for m in a.get('memories',[])[-3:]))

def initialize_pool(w,living,rng):
    """Maintain exactly 2% of living subjects, including organizations."""
    target=round(len(living)*.02)
    fixed=[k for k in ('01','02') if k in living]
    previous=[k for k in living if k not in fixed and w['actors'][k].get('genius')]
    r=rng(w,f'genius-pool:{w["period"]}')
    if len(previous)>max(0,target-len(fixed)):previous=r.sample(previous,max(0,target-len(fixed)))
    selected=fixed+previous
    selected+=r.sample([k for k in living if k not in selected],max(0,target-len(selected)))
    selected=set(selected)
    for k in living:
        a=w['actors'][k];a['genius']=k in selected
        if k in selected:a.setdefault('genius_domain',max(a['skills'],key=a['skills'].get))
    w['genius_pool']=sorted(selected)
