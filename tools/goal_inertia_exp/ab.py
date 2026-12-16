"""python ab.py <seed> <mode> [years=5]; mode: default. Prints goal change rate per year, population, median cash.
The legacy mode was removed together with CIVCHAT_GOAL_INERTIA_LEGACY."""
import sys,os,json,statistics
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
seed,mode=int(sys.argv[1]),sys.argv[2];Y=int(sys.argv[3]) if len(sys.argv)>3 else 5
if mode=='legacy':raise SystemExit('legacy mode removed: CIVCHAT_GOAL_INERTIA_LEGACY no longer exists')
import shutil,engine as e,run,adaptive,development_cycle as cycle,emotions
root=Path(f'/tmp/exp/gi_{mode}_{seed}');shutil.rmtree(root,ignore_errors=True);run.fork(run.save_dir('year0'),root)
w,p=run.load(root);w['seed']=seed;adaptive.configure(w,'adaptive');cycle.configure(w,'off',require_review=False);emotions.initialize(w)
def goals():return {k:a['life']['goal'] for k,a in w['actors'].items() if a['type']=='person' and e.live(a) and a.get('life') and a['life'].get('goal')}
rows=[];ch=tot=0;prev=goals()
for _ in range(Y*4):
    p,done=e.step(w,p,novelty=False);cur=goals()
    for k,g in cur.items():
        if k in prev:tot+=1;ch+=g!=prev[k]
    prev=cur
    if w['period']%4==0:
        live=[a for a in w['actors'].values() if a['type']=='person' and e.live(a)]
        cash=[e.amount(w,a['id'])/100 for a in live]
        rows.append(dict(year=w['period']//4,change=round(ch/max(1,tot),3),pop=len(live),median_cash=round(statistics.median(cash),1),mean_commit=round(statistics.mean([a['life'].get('commit',0) for a in live if a.get('life')]),3)));ch=tot=0
shutil.rmtree(root,ignore_errors=True)
print(json.dumps(dict(seed=seed,mode=mode,rows=rows)))
