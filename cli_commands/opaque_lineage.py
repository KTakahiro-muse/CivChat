"""run.py subcommand `opaque-lineage`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('opaque-lineage',help='read an unnamed phenomenon and its causal ancestors');a.add_argument('--run',required=True);a.add_argument('--id',required=True)


def run(args):
    import run
    import opaque_dynamics
    w,_=run.load(run.absolute(args.run))
    return run.emit(opaque_dynamics.detail(w,args.id))
