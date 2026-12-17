"""run.py subcommand `generalize`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('generalize');a.add_argument('--run',required=True);a.add_argument('--innovation',required=True);a.add_argument('--id',required=True);a.add_argument('--file',required=True,help='reviewed portable schema-2 rule');a.add_argument('--out',required=True,help='catalog destination')


def run(args):
    import run
    import emergence
    root=run.absolute(args.run);w,_=run.load(root)
    entry=emergence.generalize(w,args.innovation,args.id,json.loads(run.absolute(args.file).read_text()))
    out=run.absolute(args.out)
    catalog=json.loads(out.read_text()) if out.exists() else {'version':1,'mechanisms':[]}
    catalog['mechanisms'].append(entry)
    catalog=emergence.validate_catalog(catalog)
    tmp=out.with_name(out.name+'.tmp');tmp.write_text(json.dumps(catalog,ensure_ascii=False,indent=2));tmp.replace(out)
    return run.emit(entry)
