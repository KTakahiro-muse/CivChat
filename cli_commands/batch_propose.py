"""run.py subcommand `batch-propose`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('batch-propose');a.add_argument('--run',required=True);a.add_argument('--file',required=True)


def run(args):
    import run
    import batch_creation
    root=run.absolute(args.run);w,p=run.load(root)
    action=batch_creation.propose if args.command=='batch-propose' else batch_creation.apply
    return run.emit(action(root,w,p,json.loads(run.absolute(args.file).read_text())))
