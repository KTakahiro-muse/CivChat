"""run.py subcommand `refinement`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('refinement',help='read-only bounded joint reconstruction of a finite closed block')
    a.add_argument('--experimental',action='store_true',help='required: isolated experimental feature (opt-in inventory 2026-12-16)')
    source=a.add_mutually_exclusive_group(required=True);source.add_argument('--spec');source.add_argument('--manifest')
    a.add_argument('--seed',type=int,default=40001);a.add_argument('--max-states',type=int,default=200000);a.add_argument('--strategy',choices=['enumerate','tree'],default='enumerate')
    a.add_argument('--var',action='append');a.add_argument('--evidence',help='JSON object; alternative hypothesis, never modifies canonical draw')


def run(args):
    import run
    if not args.experimental:raise ValueError('refinement is an isolated experimental feature; pass --experimental to enable it (opt-in inventory 2026-12-16)')
    from historical_refinement import ClosedBlock
    if args.manifest:
        source=json.loads(run.absolute(args.manifest).read_text())
        block=ClosedBlock.restore(source.get('manifest',source))
    else:block=ClosedBlock(json.loads(run.absolute(args.spec).read_text()),seed=args.seed,max_states=args.max_states,strategy=args.strategy)
    evidence=json.loads(args.evidence) if args.evidence else None
    return run.emit(dict(manifest=block.export(),proposed_states=block.proposed_states,logical_states=block.logical_states,accepted_states=block.accepted_states,
        sample=block.sample(args.var,evidence=evidence),distribution=block.marginals(args.var,evidence=evidence)))
