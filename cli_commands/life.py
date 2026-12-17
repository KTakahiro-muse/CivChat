"""run.py subcommand `life`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('life');a.add_argument('--run',default=str(run.save_dir('latest')));a.add_argument('--actor',required=True);a.add_argument('--limit',type=int,default=100)


def run(args):
    import run
    import life_timeline
    root=run.absolute(args.run);w,p=run.load(root)
    if not 1<=args.limit<=10000:raise ValueError('limit 1..10000')
    return run.emit(life_timeline.life(root,w,args.actor,args.limit))
