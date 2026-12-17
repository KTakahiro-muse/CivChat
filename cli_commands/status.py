"""run.py subcommand `status`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('status');a.add_argument('--run',default=str(run.save_dir('latest')));a.add_argument('--full',action='store_true')


def run(args):
    import run
    root=run.absolute(args.run);w,p=run.load(root)
    return run.status(root,w,args.full)
