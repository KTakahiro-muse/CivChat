"""run.py subcommand `audit-origins`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('audit-origins',help='fully verify all origin snapshots referenced by latest checkpoint');a.add_argument('--run',required=True)


def run(args):
    import run
    import adaptive
    from collections import defaultdict
    root=run.absolute(args.run);w,_=run.load(root)
    groups=defaultdict(list)
    for q in w['requests']:
        if adaptive.is_origin(q):groups[q['origin_snapshot']].append(q)
    for qs in groups.values():
        cache={}
        for q in qs:adaptive.origin(root,q,verify_files=True,cache=cache)
    return run.emit(dict(origins=len(groups),requests=sum(map(len,groups.values())),verified='full'))
