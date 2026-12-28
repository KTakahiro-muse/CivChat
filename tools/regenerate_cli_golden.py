"""Regenerate test_cli_table_golden.json from the current parser.

The golden is the equivalence guard for the run.py command table
(test_cli_table.py): any deliberate change to a command's
arguments, defaults, help text, or table order updates it through
this script, never by hand. The capture mirrors the test exactly
(same ARGV table, same prog pinning, same namespace
normalisation), so a regenerated golden differs from the previous
one only where the parser actually changed.

Usage: python tools/regenerate_cli_golden.py
"""
import argparse
import json
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
os.environ['COLUMNS'] = '80'  # argparse wraps help to terminal width

import run
import test_cli_table

GOLDEN_PATH = BASE / 'test_cli_table_golden.json'


def main():
    old = json.loads(GOLDEN_PATH.read_text(encoding='utf-8'))
    parser = run.build_parser()
    parser.prog = 'run.py'
    action = next(a for a in parser._actions
                  if isinstance(a, argparse._SubParsersAction))
    choices = action.choices
    for name, sub in choices.items():
        sub.prog = f'run.py {name}'
    commands = [name for name, _ in run.COMMANDS]
    help_rows = {'__top__': {
        'exit': old['help']['__top__'].get('exit', 0),
        'stdout': parser.format_help(),
    }}
    for name in commands:
        help_rows[name] = {
            'exit': old['help'].get(name, {}).get('exit', 0),
            'stdout': choices[name].format_help(),
        }
    namespaces = {}
    for name, argv in test_cli_table.ARGV.items():
        ns = parser.parse_args(argv)
        namespaces[name] = test_cli_table.normalized_namespace(ns)
    golden = {
        'commands': commands,
        'help': help_rows,
        'namespaces': namespaces,
    }
    GOLDEN_PATH.write_text(
        json.dumps(golden, ensure_ascii=False, indent=1) + '\n',
        encoding='utf-8')
    print(f'regenerated {GOLDEN_PATH} '
          f'({len(commands)} commands, {len(namespaces)} namespaces)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
