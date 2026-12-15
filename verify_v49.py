"""Non-committing one-year benchmark and first-season host request check."""
from pathlib import Path
from collections import Counter
import json,play,engine as e,mining_lab as ml
def verify(root=Path('run')):
    w,p=play.read(root)
    assert w['period']==16
    start=dict(w['physics_meta'])
    w['reform_version']=2;w['mining_program_version']=1;w['evolution_version']=1
    seasons=[]
    before=Counter(w['event_counts'])
    for i in range(4):
        prev=Counter(w['event_counts'])
        p,done=e.step(w,p,novelty=False)
        assert done
        e.audit(w,p)
        seasons.append(dict(period=w['period'],events=dict(Counter(w['event_counts'])-prev),mining=ml.summary(w,p)))
    l=w['mining_lab']
    result=dict(base_period=16,benchmark_end_period=w['period'],novelty_enabled=False,physics_start=start,physics_end=w['physics_meta'],mining=ml.summary(w,p),trials=l['trials'],events=dict(Counter(w['event_counts'])-before),seasons=seasons,geniuses=[dict(id=k,name=a['name'],domain=a['genius_domain']) for k,a in w['actors'].items() if a.get('genius') and e.live(a)])
    w,p=play.read(root)
    p=play.advance(w,p,None,'host')
    subjects=[]
    while w['request']:
        r=w['request'];s=r['subject']
        subjects.append({k:s.get(k) for k in ('profile','id','origin','genius','genius_domain','genius_initiative')})
        play.resolve(w,dict(batch=r['batch'],defer='検証分岐内のみ、発案しない'))
    e.audit(w,p)
    result['first_season_requests']=subjects
    result['actual_checkpoint_period']=play.read(root)[0]['period']
    return result
if __name__=='__main__':
    print(json.dumps(verify(),ensure_ascii=False,indent=2))
