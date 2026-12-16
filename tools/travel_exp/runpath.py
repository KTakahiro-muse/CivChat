"""python runpath.py SEED OUT [--universal-travel]: run.py path (advance --start year0, 10y, phase off, no review) with w['seed']=SEED.
Prints trade/travel counts. Keep OUT under /tmp."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import run
seed,out,extra=int(sys.argv[1]),sys.argv[2],sys.argv[3:]
orig=run.load
def load(root):
    w,p=orig(root)
    if w is not None and w['period']==0 and not w.get('_seeded'):w['seed']=seed;w['_seeded']=1
    return w,p
run.load=load
sys.argv=['run.py','advance','--start','year0','--out',out,'--years','10','--phase','off','--annual-review','off',*extra]
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):run.main()
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import travel_metrics
print(json.dumps(dict(seed=seed,flag=bool(extra),**{k:v for k,v in travel_metrics.metrics(out).items() if k!='run'})))
