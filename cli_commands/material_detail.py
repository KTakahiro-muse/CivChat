"""run.py subcommand `material-detail`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('material-detail',help='read authoritative quarterly regional material ledger');a.add_argument('--run',required=True);a.add_argument('--period',type=int,required=True)


def run(args):
    import run
    import material_economy
    w,_=run.load(run.absolute(args.run))
    return run.emit(material_economy.detail(w,args.period))
