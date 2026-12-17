"""run.py subcommand `dedup`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('dedup',help='offline content-addressed migration of checkpoints and origins')
    a.add_argument('--run',required=True);a.add_argument('--dry-run',action='store_true')


def run(args):
    import run
    import chunk_storage
    return run.emit(chunk_storage.migrate(run.absolute(args.run),dry_run=args.dry_run))
