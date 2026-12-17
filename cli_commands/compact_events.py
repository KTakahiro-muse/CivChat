"""run.py subcommand `compact-events`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('compact-events',help='offline lossless conversion of event payloads')
    a.add_argument('--run',required=True)


def run(args):
    import run
    import event_codec
    return run.emit(event_codec.migrate(run.absolute(args.run)))
