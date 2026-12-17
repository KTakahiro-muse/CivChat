"""run.py subcommand `optimize-events`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('optimize-events',help='offline lossless integer-key event schema migration')
    a.add_argument('--run',required=True)


def run(args):
    import run
    import event_schema
    return run.emit(event_schema.migrate(run.absolute(args.run)))
