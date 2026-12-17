"""run.py subcommand `origin`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('origin');a.add_argument('--run',required=True);a.add_argument('--id',required=True);a.add_argument('--full',action='store_true')


def run(args):
    import run
    import adaptive
    root=run.absolute(args.run);w,p=run.load(root)
    q=next((q for q in w['requests'] if q['id']==args.id and adaptive.is_origin(q)),None)
    if q is None:raise ValueError('unknown origin')
    snapshot=adaptive.origin(root,q,verify_files=args.full)
    if args.full:return run.emit(snapshot)
    return run.emit(dict(request=q['id'],subject=q['view'],context=adaptive.context(w,q),actor=snapshot['actors'][q['actor']],cash=snapshot['money'][q['actor']]))
