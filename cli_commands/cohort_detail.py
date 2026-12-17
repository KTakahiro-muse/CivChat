"""run.py subcommand `cohort-detail`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('cohort-detail',help='read-only authoritative age counts or conditional anonymous identity')
    a.add_argument('--run',required=True);a.add_argument('--region',required=True);a.add_argument('--period',type=int,required=True)
    a.add_argument('--age',type=int);a.add_argument('--rank',type=int);a.add_argument('--death',action='store_true',help='rank among deaths of the opening age cohort')
    a.add_argument('--journey',action='store_true',help='include regional movements in anonymous identity history')
    a.add_argument('--follow-to',type=int,help='follow observed identity to a later committed annual period')


def run(args):
    import run
    import demographic_cohorts as dem
    w,_=run.load(run.absolute(args.run))
    if not dem.enabled(w):raise ValueError('demographic cohorts not enabled')
    if (args.age is None)!=(args.rank is None):raise ValueError('specify both --age and --rank for identity')
    if sum((args.journey,args.death,args.follow_to is not None))>1:raise ValueError('journey, death and follow are separate queries')
    if (args.death or args.journey or args.follow_to is not None) and args.age is None:raise ValueError('identity query requires age and rank')
    if args.age is None:return run.emit(dem.summary(w,args.region,args.period))
    if args.follow_to is not None:return run.emit(dem.follow_at(w,args.region,args.period,args.age,args.rank,args.follow_to))
    query=dem.death_at if args.death else dem.journey_at if args.journey else dem.person_at
    return run.emit(query(w,args.region,args.period,args.age,args.rank))
