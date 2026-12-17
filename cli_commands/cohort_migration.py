"""run.py subcommand `cohort-migration`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('cohort-migration',help='read-only migration flow or anonymous migrant identity')
    a.add_argument('--run',required=True);a.add_argument('--period',type=int,required=True)
    a.add_argument('--origin');a.add_argument('--destination');a.add_argument('--age',type=int);a.add_argument('--rank',type=int)


def run(args):
    import run
    import demographic_cohorts as dem,cohort_migration as mig
    w,_=run.load(run.absolute(args.run))
    if not mig.enabled(w):raise ValueError('cohort migration not enabled')
    fields=(args.origin,args.destination,args.age,args.rank)
    if all(x is None for x in fields):return run.emit(mig.summary(w,args.period))
    if any(x is None for x in fields):raise ValueError('migrant query requires origin, destination, age, rank')
    return run.emit(dem.migrant_at(w,args.period,*fields))
