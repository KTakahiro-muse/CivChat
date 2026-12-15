"""B-plan check: python graft_ab.py <seed> <out.json> [years=5]. Warm-up copy -> graft into fresh year0 -> real years (off)."""
import sys,json,statistics,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
seed,out=int(sys.argv[1]),Path(sys.argv[2]);Y=int(sys.argv[3]) if len(sys.argv)>3 else 5
import run,engine as e,adaptive,development_cycle as cycle,emotions,warmup
def fresh(tag):
    root=Path(f'/tmp/exp/g_{tag}_{seed}');shutil.rmtree(root,ignore_errors=True);run.fork(run.save_dir('year0'),root)
    w,p=run.load(root);w['seed']=seed;return w,p
w1,p1=fresh('w');adaptive.configure(w1,'adaptive');warmup.advance_copy(w1,p1,4)
w,p=fresh('r');adaptive.configure(w,'adaptive');cycle.configure(w,'off',require_review=False);emotions.initialize(w)
info=warmup.graft(w,w1);del w1;rows=[];prev=0
for _ in range(Y*4):
    p,done=e.step(w,p,novelty=False);assert done
    if w['period']%4==0:
        live=[k for k,a in w['actors'].items() if e.live(a) and a['type']=='person'];f=w['event_counts'].get('institution_founded',0)
        rows.append(dict(year=w['period']//4,adults=len(live),median=round(statistics.median(w['money'][k]/100 for k in live),1),founded=f-prev,active=sum(g.get('status','active')=='active' for g in w['institutions'].values())));prev=f
out.write_text(json.dumps(dict(seed=seed,info=info,rows=rows)));shutil.rmtree(f'/tmp/exp/g_w_{seed}',ignore_errors=True);shutil.rmtree(f'/tmp/exp/g_r_{seed}',ignore_errors=True)
