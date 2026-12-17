"""run.py subcommand `compact`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('compact',help='losslessly compress existing checkpoints (run must be idle)')
    a.add_argument('--run',required=True);a.add_argument('--dry-run',action='store_true')


def run(args):
    import run
    import checkpoint_storage
    return run.emit(checkpoint_storage.compact_run(run.absolute(args.run),dry_run=args.dry_run))
