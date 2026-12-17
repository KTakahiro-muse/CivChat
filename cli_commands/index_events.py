"""run.py subcommand `index-events`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('index-events',help='build compact personal-event index on an idle run')
    a.add_argument('--run',required=True)


def run(args):
    import run
    import event_subject_index
    return run.emit(event_subject_index.build(run.absolute(args.run)))
