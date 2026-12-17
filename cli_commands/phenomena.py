"""run.py subcommand `phenomena`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('phenomena');a.add_argument('--run',default=str(run.save_dir('latest')));a.add_argument('--actor');a.add_argument('--limit',type=int,default=20);a.add_argument('--relations-only',action='store_true')


def run(args):
    import run
    import phenomena
    root=run.absolute(args.run);w,p=run.load(root)
    if not phenomena.enabled(w):return run.emit({'enabled':False})
    if not 1<=args.limit<=1000:raise ValueError('limit 1..1000')
    if args.actor:
        if args.actor not in w['actors']:raise ValueError('unknown actor')
        rows=phenomena.context(w,args.actor,12 if args.relations_only else args.limit)
        if args.relations_only:rows=[q for q in rows if 'relation' in q][:args.limit]
        return run.emit({'summary':phenomena.summary(w),'actor':args.actor,'phenomena':rows})
    state=phenomena.state(w)
    rows=(q for q in state['items'].values() if not args.relations_only or 'relation' in q)
    return run.emit({'summary':phenomena.summary(w),'phenomena':[{k:q[k] for k in ('id','origin','source','channel','strength','attention','status','peak','peak_members','cycles','history')}|({'relation':q['relation']} if 'relation' in q else {})|{'members':len(q['members'])} for q in sorted(rows,key=lambda x:(x['peak_members'],x['peak'],x['id']),reverse=True)[:args.limit]]})
