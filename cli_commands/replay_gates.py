"""run.py subcommand `replay-gates`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('replay-gates',help='replay a run\'s recorded gate decisions (gate_decisions.jsonl) onto a fresh fork and compare')
    a.add_argument('--run',required=True);a.add_argument('--out',required=True);a.add_argument('--target',type=int)


def run(args):
    import run
    import gate_replay
    return run.emit(gate_replay.replay_run(run.absolute(args.run),run.absolute(args.out),args.target))
