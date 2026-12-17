"""run.py subcommand `conditional-detail`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('conditional-detail',help='read-only conditional reconstruction from a completed checkpoint')
    a.add_argument('--run',required=True);a.add_argument('--region',required=True);a.add_argument('--period',required=True,type=int)
    a.add_argument('--kind',required=True,choices=['person','death','opportunity'])
    a.add_argument('--start-index',type=int);a.add_argument('--stop-index',type=int)


def run(args):
    import run
    import conditional_history
    w,_=run.load(run.absolute(args.run))
    return run.emit(conditional_history.query(w,args.region,args.period,args.kind,args.start_index,args.stop_index))
