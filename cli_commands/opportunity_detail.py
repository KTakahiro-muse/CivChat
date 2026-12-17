"""run.py subcommand `opportunity-detail`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('opportunity-detail',help='read an executed opaque opportunity and its interpretations');a.add_argument('--run',required=True);a.add_argument('--id',required=True)


def run(args):
    import run
    import causal_opportunities
    w,_=run.load(run.absolute(args.run))
    return run.emit(causal_opportunities.details(w,args.id))
