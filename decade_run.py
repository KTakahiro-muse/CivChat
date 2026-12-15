"""Interactive decade runner: requests are printed, the upper model supplies
individual answers and their concrete implementation specifications."""
import json,sys,copy
from pathlib import Path
import play,engine as e,evolution as evo,innovation_runtime as ir
from collections import Counter
ROOT=Path('run'); OUT=Path('decade_logs');OUT.mkdir(exist_ok=True)
def out(x):print(json.dumps(x,ensure_ascii=False,separators=(',',':')),flush=True)
def read():
    while True:
        line=sys.stdin.readline()
        if not line:raise EOFError()
        try:return json.loads(line)
        except json.JSONDecodeError as exc:out({'error':str(exc)})
def compact(q):
    v=q['view'];return dict(id=q['id'],name=v.get('name'),job=v['occupation'],origin=v.get('origin'),gen=v.get('genius'),auth=v.get('mining_authorized'),cash=round(v['cash']),debt=v.get('arrears'),mem=[[m['activity'],round(m['reward'],2)] for m in v['memories'][-3:]],kn=v['knowledge'][-3:],contacts=[[x['activity'],[(j['id'],j['occupation']) for j in x['peers']]] for x in v.get('collective_context',{}).get('observed_patterns',[])])
def module_for(rid,spec):
    ir.validate(spec)
    src='import innovation_runtime as runtime\nSPEC='+repr(spec)+'\ndef self_test():return runtime.validate(SPEC)\ndef on_start(w,p,record,state,api,actor):return runtime.run(w,p,record,state,api,actor,SPEC)\n'
    path=evo.path_for(rid);path.write_text(src)
def summary(w,report):
    return dict(period=w['period'],year=report['year'],season=report['season'],adult=report['adult_count'],minor=report['minor_count'],median=report['median_sol'],mine=len(report['mining']),originals=report['physics']['originals'],tech=report['mining_program']['tech'],devices=len(report['mining_program']['devices']),upper=report['decisions'].get('upper',0))
w,p=play.read(ROOT);assert w['period']>=16
while w['period']<56:
    p=play.advance(w,p,None,'host')
    pending=[q for q in w['requests'] if q['status']=='pending']
    out(dict(summary=summary(w,w['reports'][-1]),requests=[compact(q) for q in pending]))
    if pending:
        rows=read()
        assert len(rows)==len(pending),('wrong count',len(rows),len(pending))
        for row,q in zip(rows,pending):
            assert row[0]==q['actor'],(row[0],q['actor'])
            rid=q['id'];name,idea,context,spec=row[1:]
            r=w['request'];assert r['subject']['id']==rid
            # Each answer and explicit mechanism is authored against this request.
            play.resolve(w,dict(batch=r['batch'],innovation=dict(name=name,idea=idea,circumstances=context)))
            module_for(rid,spec);evo.install(w,rid)
        assert not w['request'] and not evo.outstanding(w)
    w['reports'][-1]['innovations']=[{k:v for k,v in row.items() if k!='state'} for row in w.get('innovations',[])]
    e.audit(w,p)
    # Full report and enacted response history emitted every season; persist annual checkpoints.
    e.save(OUT/f'season-{w["period"]:03}.json',w['reports'][-1])
    if w['period']%4==0:
        play.commit(ROOT,w,p)
        out(dict(committed=w['period'],innovations=len(w.get('innovations',[]))))
out({'done':w['period']})
