"""run.py subcommand `archive-events`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('archive-events',help='offline reversible block archive for committed history')
    a.add_argument('--run',required=True);a.add_argument('--keep-segments',type=int,default=2)


def run(args):
    import run
    import event_archive
    root=run.absolute(args.run)
    if args.command=='archive-events':return run.emit(event_archive.archive(root,args.keep_segments))
    if args.command=='verify-events':
        result=event_archive.verify(root)
        if args.digest:
            n,digest,_=event_archive.logical_digest(root);result.update(logical_events=n,logical_sha256=digest)
        return run.emit(result)
    return run.emit(event_archive.restore_sqlite(root,run.absolute(args.out)))
