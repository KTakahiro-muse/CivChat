"""python ab.py <old|new> <seed> [years=10]: run.py year0 with new-world defaults (new) or --legacy-run (old), seed overridden.
Prints one JSON line of metrics. Output branch in /tmp/exp is removed."""
import sys,json,shutil,collections
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
mode,seed=sys.argv[1],int(sys.argv[2]);Y=sys.argv[3] if len(sys.argv)>3 else '10'
import run,engine as e
out=Path(f'/tmp/exp/def_{mode}_{seed}');shutil.rmtree(out,ignore_errors=True);out.parent.mkdir(exist_ok=True)
orig=run.load;src=run.save_dir('year0')
def load(root,*a,**k):
    r=orig(root,*a,**k)
    if r[0]['period']==0:r[0]['seed']=seed
    return r
run.load=load
sys.argv=['run.py','advance','--start','year0','--out',str(out),'--years',Y,'--phase','off','--annual-review','off']+(['--legacy-run'] if mode=='old' else [])
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):run.main()
w,_=orig(out);c=w['event_counts']
persons=[a for a in w['actors'].values() if a['type']=='person'];names=collections.Counter(a['name'] for a in persons)
live=[a for a in persons if e.live(a)]
print(json.dumps(dict(mode=mode,seed=seed,years=Y,trade=c.get('regional_trade',0),sale=c.get('sale',0),marriage=c.get('marriage',0),birth=c.get('birth',0),death=c.get('death',0),migration=c.get('migration',0),
  live=len(live),persons=len(persons),dup_name_pct=round(100*sum(n for n in names.values() if n>1)/len(persons),1),events=sum(c.values()))))
shutil.rmtree(out,ignore_errors=True)
