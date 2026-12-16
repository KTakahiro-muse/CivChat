"""python ab.py <seed> <default> [years=10]: per year deaths (adult/minor), births, minors, population, grief records.
The legacy mode was removed together with CIVCHAT_LEGACY_MINOR_DEATH."""
import sys,os,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
seed,mode=int(sys.argv[1]),sys.argv[2];Y=int(sys.argv[3]) if len(sys.argv)>3 else 10
if mode=='legacy':raise SystemExit('legacy mode removed: CIVCHAT_LEGACY_MINOR_DEATH no longer exists')
import shutil,engine as e,run,adaptive,development_cycle as cycle,emotions
root=Path(f'/tmp/exp/md_{mode}_{seed}');shutil.rmtree(root,ignore_errors=True);run.fork(run.save_dir('year0'),root)
w,p=run.load(root);w['seed']=seed;w.update(minor_mortality=1,pop_tracked=1,food_pressure=1);adaptive.configure(w,'adaptive');cycle.configure(w,'off',require_review=False);emotions.initialize(w);rows=[];prev=(0,0)
for _ in range(Y*4):
    p,done=e.step(w,p,novelty=False)
    if w['period']%4==0:
        ch=w['children'];adults=sum(1 for a in w['actors'].values() if a['type']=='person' and e.live(a))
        dm=sum(1 for c in ch.values() if c.get('died') is not None and c.get('died')==w['period']-1)
        d=w['event_counts'].get('death',0);b=w['event_counts'].get('birth',0)
        ages=[c['age'] for c in ch.values() if not c.get('adult')]
        rows.append(dict(year=w['period']//4,deaths_total=d-prev[0],minor_deaths=dm,births=b-prev[1],adults=adults,minors=len(ages),infants=sum(a==0 for a in ages),pop=w['population_history'][-1],mourning=len(w.get('mourning',{}))));prev=(d,b)
shutil.rmtree(root,ignore_errors=True)
print(json.dumps(dict(seed=seed,mode=mode,rows=rows)))
