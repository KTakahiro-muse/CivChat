"""run.py subcommand `seal-experiment`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('seal-experiment');a.add_argument('--run',required=True)
    a.add_argument('--experimental',action='store_true',help='required: isolated experimental feature (opt-in inventory 2026-12-16)')
    a.add_argument('--code-revision',required=True,help='exact simulator revision (include dirty diff identifier if applicable)')


def run(args):
    import run
    if not args.experimental:raise ValueError(args.command+' is an isolated experimental feature; pass --experimental to enable it (opt-in inventory 2026-12-16)')
    import experiment_manifest as manifest
    root=run.absolute(args.run)
    result=manifest.seal(root,code_revision=args.code_revision) if args.command=='seal-experiment' else manifest.verify(root)
    return run.emit(dict(checkpoint=result['checkpoint'],period=result['period'],event_seq=result['event_seq'],files=len(result['files']),bytes=sum(x['bytes'] for x in result['files'].values()),code_revision=result['code_revision'],manifest=str(root/manifest.NAME)))
