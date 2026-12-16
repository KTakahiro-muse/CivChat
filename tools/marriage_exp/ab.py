"""python ab.py <seed> <mode> [years=4]; mode: default | up | down.
up/down apply the emergence op adjust_marriage (via causal_rules.effect) once per region after year 1.
The legacy mode was removed together with CIVCHAT_MARRIAGE_LEGACY."""
import sys,os,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
seed,mode=int(sys.argv[1]),sys.argv[2];Y=int(sys.argv[3]) if len(sys.argv)>3 else 4
if mode=='legacy':raise SystemExit('legacy mode removed: CIVCHAT_MARRIAGE_LEGACY no longer exists')
import shutil,engine as e,causal_rules as cr,run,adaptive,development_cycle as cycle,emotions
root=Path(f'/tmp/exp/m_{mode}_{seed}');shutil.rmtree(root,ignore_errors=True);run.fork(run.save_dir('year0'),root)
w,p=run.load(root);w['seed']=seed;adaptive.configure(w,'adaptive');cycle.configure(w,'off',require_review=False);emotions.initialize(w);rows=[];prev=0
class Api:clamp=staticmethod(e.clamp)
def spouses():return sum(1 for a in w['actors'].values() if a.get('spouse') and e.live(a))//2
for _ in range(Y*4):
    p,done=e.step(w,p,novelty=False)
    if w['period']%4==0:
        y=w['period']//4;m=w['event_counts'].get('marriage',0);rows.append(dict(year=y,marriages=m-prev,couples=spouses()));prev=m
        if y==1 and mode in('up','down'):
            s=1 if mode=='up' else -1;seen=set()
            for k,a in sorted(w['actors'].items()):
                if a['type']=='person' and e.live(a) and a.get('market') and a['market'] not in seen:
                    seen.add(a['market'])
                    for f,v in(('trust',.05),('rate',.04)):cr.effect(w,{'id':'x'},{},{},Api,k,None,dict(op='adjust_marriage',field=f,value=s*v))
shutil.rmtree(root,ignore_errors=True)
print(json.dumps(dict(seed=seed,mode=mode,rows=rows,table=w.get('marriage'))))
