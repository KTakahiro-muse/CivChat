"""run.py subcommand `emotions`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('emotions')
    a.add_argument('--run',default=str(run.save_dir('latest')))
    a.add_argument('--actor',required=True);a.add_argument('--limit',type=int,default=30);a.add_argument('--period',type=int)


def run(args):
    import run
    import play
    cmd=[args.command,'--run',str(run.absolute(args.run))]
    for key in ('file','innovation','actor','limit','period'):
        value=getattr(args,key,None)
        if value is not None:cmd.extend(['--'+key,str(value)])
    sys.argv=[str(run.BASE/'play.py'),*cmd]
    return play.main()
