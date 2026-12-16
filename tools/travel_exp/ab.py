"""python ab.py <seed> <mode> [years=10]; mode: legacy | universal.
Prints travel count, distinct travelers/destinations, regional_trade, migration, population per run."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
seed,mode=int(sys.argv[1]),sys.argv[2];Y=int(sys.argv[3]) if len(sys.argv)>3 else 10
import shutil,engine as e,run,adaptive,development_cycle as cycle,emotions
root=Path(f'/tmp/exp/tv_{mode}_{seed}');shutil.rmtree(root,ignore_errors=True);run.fork(run.save_dir('year0'),root)
w,p=run.load(root);w['seed']=seed
if 'plain' not in sys.argv[4:]:adaptive.configure(w,'adaptive')
cycle.configure(w,'off',require_review=False);emotions.initialize(w)
if mode=='universal':w['universal_travel']=1
trips=[];orig=e.log
def log(w,kind,**kw):
    if kind=='travel':trips.append((kw['actor'],kw['destination']))
    return orig(w,kind,**kw)
e.log=log
for _ in range(Y*4):p,done=e.step(w,p,novelty=False)
c=w['event_counts'];live=[a for a in w['actors'].values() if a['type']=='person' and e.live(a)]
shutil.rmtree(root,ignore_errors=True)
print(json.dumps(dict(seed=seed,mode=mode,travel=len(trips),travelers=len({t[0] for t in trips}),dests=len({t[1] for t in trips}),
  regional_trade=c.get('regional_trade',0),migration=c.get('migration',0),sale=c.get('sale',0),birth=c.get('birth',0),death=c.get('death',0),pop=len(live))))
