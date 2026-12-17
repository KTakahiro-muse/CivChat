"""run.py subcommand `events`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('events');a.add_argument('--run',default=str(run.save_dir('latest')));a.add_argument('--kind');a.add_argument('--period',type=int);a.add_argument('--limit',type=int,default=30)


def run(args):
    import run
    import event_journal
    if not 0<args.limit<=10000:raise ValueError('event limit 1..10000')
    return run.emit(event_journal.query(run.absolute(args.run),args.kind,args.period,args.limit))
