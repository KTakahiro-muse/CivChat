"""Norm registry per year: python run.py <seed> <years> (env CIVCHAT_NORM_* set outside). Off-phase, no emergence."""
import sys,json,shutil
from pathlib import Path
code=str(Path(__file__).resolve().parents[2]);sys.path.insert(0,code)
seed,Y=int(sys.argv[1]),int(sys.argv[2])
import run,engine as e,adaptive,development_cycle as cycle,emotions
root=Path(f'/tmp/exp/norm_{seed}_{__import__('os').getpid()}');shutil.rmtree(root,ignore_errors=True)
run.fork(run.save_dir('year0'),root);w,p=run.load(root);adaptive.configure(w,'adaptive');cycle.configure(w,'off',require_review=False);emotions.initialize(w)
w['seed']=seed;prev={};rows=[]
for _ in range(Y*4):
    p,done=e.step(w,p,novelty=False);assert done
    if w['period']%4==0:
        ec=dict(w['event_counts']);d=lambda k:ec.get(k,0)-prev.get(k,0);n=w['ordinary_norms']
        rows.append(dict(year=w['period']//4,norms=len(n),composite=sum('parents' in x for x in n.values()),created=d('ordinary_norm_created'),combined=d('ordinary_norm_combined'),forgotten=d('ordinary_norm_forgotten')));prev=ec
print(json.dumps(dict(seed=seed,rows=rows)));shutil.rmtree(root,ignore_errors=True)
