"""Warm-up A/B: python ab.py <base|warm> <seed> <out.json> [real_years=10]. Off-phase, no emergence."""
import sys,json,statistics,shutil
from pathlib import Path
code=str(Path(__file__).resolve().parents[2]);sys.path.insert(0,code)
cond,seed,out=sys.argv[1],int(sys.argv[2]),Path(sys.argv[3]);Y=int(sys.argv[4]) if len(sys.argv)>4 else 10
import run,engine as e,adaptive,development_cycle as cycle,emotions
root=Path(f'/tmp/exp/ab_{cond}_{seed}');shutil.rmtree(root,ignore_errors=True)
run.fork(run.save_dir('year0'),root);w,p=run.load(root);adaptive.configure(w,'adaptive');cycle.configure(w,'off',require_review=False);emotions.initialize(w)
w['seed']=seed;off=4 if cond=='warm' else 0;rows=[];prev={}
for _ in range((Y+off)*4):
    p,done=e.step(w,p,novelty=False);assert done
    if w['period']%4==0:
        live=[k for k,a in w['actors'].items() if e.live(a) and a['type']=='person']
        cash=sorted(w['money'][k]/100 for k in live);ec=dict(w['event_counts']);d=lambda k:ec.get(k,0)-prev.get(k,0)
        rows.append(dict(year=w['period']//4-off,adults=len(live),median=round(statistics.median(cash),1),world_pop=sum(r['population'] for r in w['regions'].values()),**{k:d(k) for k in('birth','death','institution_founded','phenomenon_seed')}));prev=ec
out.write_text(json.dumps(dict(cond=cond,seed=seed,rows=rows),ensure_ascii=False));shutil.rmtree(root,ignore_errors=True)
