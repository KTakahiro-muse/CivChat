"""Headless regression fixture, never promotes or modifies a history.
One identical initial checkpoint, different subsequent random streams.
The annual human/AI review gate is bypassed ONLY in this transient test.
"""
import argparse,json,pathlib,time,hashlib
import play,engine as e,development_cycle as cycle,phenomena
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--seed',type=int,default=40001);ap.add_argument('--seasons',type=int,default=12)
    args=ap.parse_args()
    if not 1<=args.seasons<=40:ap.error('seasons 1..40')
    root=pathlib.Path(__file__).resolve().parent/'run_year0'
    w,p=play.read(root);assert w['period']==0
    w['seed']=args.seed;w['social_dynamics_version']=1
    w['development_cycle']['phase']='off';w['development_cycle']['require_review']=False
    t=time.monotonic()
    for _ in range(args.seasons):
        p=play.advance(w,p);e.audit(w,p)
        a=w['reports'][-1]
        print(json.dumps({'period':w['period'],'phenomena':a.get('phenomena'),'institutions':sum(g.get('status','active')=='active' for g in w.get('institutions',{}).values()),'trials':a['events']['mining'],'median':a['median_sol'],'elapsed':round(time.monotonic()-t,2)},ensure_ascii=False),flush=True)
    events={k:v for k,v in w['event_counts'].items() if k.startswith(('phenomenon_','ordinary_','institution_','contract_','mining_replica'))}
    state=phenomena.state(w);q=max(state['items'].values(),key=lambda q:(q['peak_members'],q['peak'],q['id']),default=None)
    print(json.dumps({'seed':w['seed'],'period':w['period'],'events':events,'requests':len(w['requests']),
          'largest_ever':q['peak_members'] if q else 0,'largest_detail':{k:q[k] for k in ('origin','source','born','peak','peak_members','status','history')} if q else None,
          'money_conserved':sum(w['money'].values())==w['money_initial'],'devices':len(p.devices) if p else 0,
          'digest':hashlib.sha256(json.dumps(state,sort_keys=True).encode()).hexdigest()},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
