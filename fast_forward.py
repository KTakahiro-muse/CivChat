"""Compatibility wrapper: annual-gated batch execution with event journal."""
import argparse,json
from pathlib import Path
import run as runner
def run(source,dest,seasons):
    if not (dest/'LATEST').exists():runner.fork(source,dest)
    w,p=runner.load(dest)
    plan=dict(start=w['period'],target=w['period']+seasons,segments=[dict(end=w['period']+seasons,phase='off')])
    (dest/'plan.json').write_text(json.dumps(plan))
    runner.advance(dest,w,p,plan)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--source',type=Path,default=Path('run'));ap.add_argument('--out',type=Path,required=True);ap.add_argument('--seasons',type=int,default=40)
    a=ap.parse_args();run(a.source,a.out,a.seasons)
