"""run.py subcommand `interpret`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('interpret');a.add_argument('--run',required=True);a.add_argument('--kind',required=True);a.add_argument('--id',required=True);a.add_argument('--field',required=True);a.add_argument('--value',required=True);a.add_argument('--evidence',action='append',required=True)


def run(args):
    import run
    import adaptive,semantics,play,event_journal,engine
    root=run.absolute(args.run);w,p=run.load(root)
    opaque=args.command=='interpret' and args.kind in ('causal_opportunity','opaque_phenomenon')
    if not opaque and not adaptive.enabled(w):raise ValueError('requires v6')
    with event_journal.Capture(root,w,engine) as journal:
        if args.command=='interpret':
            result=semantics.assign(w,args.kind,args.id,args.field,args.value,args.evidence)
            if not opaque:engine.log(w,'semantic_field_assigned',entity=args.id,field=args.field,_period=w['period'])
        else:
            if run.gate(w):raise ValueError('finish current gate first')
            adaptive.mark_blocked(w,args.id,args.reason)
            q=next(q for q in w['requests'] if q['id']==args.id)
            q.update(status='ready_semantic',gate_reason='unsupported_effect')
            q=adaptive.activate(w);d=adaptive.decision(w,q)
            w['choices'].append(d);w['request']=play.request(w,q,d,[q['gate_reason']])
            engine.log(w,'innovation_semantic_due',request=q['id'],reason=q['gate_reason'],_period=w['period'])
            result=w['request']
        play.commit(root,w,p,journal)
    return run.emit(result)
