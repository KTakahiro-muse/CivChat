"""Read-only: travel / trade / migration counts of a finished run.
Usage: python tools/travel_metrics.py RUN_DIR [RUN_DIR ...]"""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import event_journal

def metrics(root):
    q=lambda k:event_journal.query(root,kind=k,limit=10**7)['events']
    tr=q('travel');dest={}
    for e in tr:dest[e['destination']]=dest.get(e['destination'],0)+1
    ev=lambda k:len(q(k))
    return dict(run=Path(root).name,travel=len(tr),travelers=len({e['actor'] for e in tr}),
                travel_dests=len(dest),regional_trade=ev('regional_trade'),migration=ev('migration'),
                sale=ev('sale'),birth=ev('birth'),death=ev('death'))

if __name__=='__main__':
    for r in sys.argv[1:]:print(json.dumps(metrics(r),ensure_ascii=False))
