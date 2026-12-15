"""Smoke comparison. Uses explicitly synthetic rules; not a claimed history."""
import json,time,sys
from pathlib import Path
import run,play,engine as e,evolution as evo,event_journal as journal,adaptive,development_cycle as cycle,structural
def main(mode,root):
    root=Path(root).resolve();run.fork(run.save_dir('year0'),root)
    w,p=run.load(root);adaptive.configure(w,'immediate' if mode=='on' else 'adaptive');cycle.configure(w,'off' if mode=='off' else 'on')
    start=time.monotonic();gates=[];checked=set()
    def commit_step():
        nonlocal p
        with journal.Capture(root,w,e) as j:
            p=play.advance(w,p,origin_root=root);play.commit(root,w,p,j)
    while w['period']<4:
        commit_step();w,p=run.load(root)
        if w['request']:
            gates.append(w['period'])
            with journal.Capture(root,w,e) as j:
                while w['request']:
                    req=w['request'];rid=req['subject']['id'];q=next(q for q in w['requests'] if q['id']==rid)
                    original=adaptive.origin(root,q);checked.add(q['origin_snapshot'])
                    assert original['period']==q['period']
                    key='test:'+rid
                    spec=dict(schema=2,rules=[dict(id='test',selector='origin',probability=1.,hours=2, effects=[dict(op='define_criterion',key=key,activity='learn',weight=.5,initial=.7,label='TEST'),dict(op='adjust_value',field='curiosity',value=.01)],outcome=dict(effect=0,minimum=1))])
                    play.resolve(w,{'batch':req['batch'],'innovation':dict(name='TEST:'+rid,idea='synthetic smoke rule',circumstances='not a narrative interpretation')})
                    evo.path_for(rid).with_suffix('.json').write_text(json.dumps(spec));evo.install(w,rid)
                    e.log(w,'rule_installed',innovation=rid,_period=w['period'])
                play.commit(root,w,p,j)
        # Reload and audit at every seasonal stop.
        w,p=run.load(root)
        r=w['reports'][-1];print(mode,w['period'],'median',r['median_sol'],'held',sum(q['status']=='held' for q in w['requests']),'gates',gates,flush=True)
    assert cycle.due(w)
    assert not any(q['status'] in ('held','ready_semantic','pending') for q in w['requests'])
    if mode!='off':assert len(w['requests'])==22
    with journal.Capture(root,w,e) as j:
        cycle.review(w,dict(period=w['period'],expert='SMOKE TEST — not a historical review',findings=['Tested gate mechanics only'],changes=[]))
        play.commit(root,w,p,j)
    w,p=run.load(root);e.audit(w,p)
    for q in w['requests']:
        if q['origin_snapshot'] not in checked:adaptive.origin(root,q);checked.add(q['origin_snapshot'])
    summary=dict(mode=mode,period=w['period'],seconds=round(time.monotonic()-start,2),gates=gates,requests=len(w['requests']),implemented=len(w.get('innovations',[])),expired=sum(q['status']=='expired_uninterpreted' for q in w['requests']),snapshots=len(checked),criteria=structural.state(w)['history'][-1],audit='passed',median=w['reports'][-1]['median_sol'])
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    (root/'validation.json').write_text(json.dumps(summary,indent=2))
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
