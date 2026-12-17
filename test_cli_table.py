"""Equivalence guard for the run.py command table (refactor 2026-12-17).

The golden file was captured from the pre-refactor run.py (all help
output and representative-parse Namespaces). Any change to a command's
arguments, defaults, help text, or the table order must show up here as
a deliberate golden update, never as silent drift.
"""
import argparse
import json
import os
import unittest
from pathlib import Path

os.environ['COLUMNS'] = '80'  # argparse wraps help to the terminal width

import run

GOLDEN = json.loads(
    (Path(__file__).parent / 'test_cli_table_golden.json').read_text(encoding='utf-8'))

ARGV = {
    'refinement': ['refinement', '--spec', '{}'],
    'status': ['status'],
    'compact': ['compact', '--run', '/tmp/x'],
    'dedup': ['dedup', '--run', '/tmp/x', '--dry-run'],
    'compact-events': ['compact-events', '--run', '/tmp/x'],
    'optimize-events': ['optimize-events', '--run', '/tmp/x'],
    'archive-events': ['archive-events', '--run', '/tmp/x', '--keep-segments', '3'],
    'verify-events': ['verify-events', '--run', '/tmp/x', '--digest'],
    'export-events': ['export-events', '--run', '/tmp/x', '--out', '/tmp/y'],
    'index-events': ['index-events', '--run', '/tmp/x'],
    'seal-experiment': ['seal-experiment', '--run', '/tmp/x', '--code-revision', 'abc'],
    'verify-experiment': ['verify-experiment', '--run', '/tmp/x'],
    'advance': ['advance'],
    'material-detail': ['material-detail', '--run', '/tmp/x', '--period', '4'],
    'cohort-detail': ['cohort-detail', '--run', '/tmp/x', '--region', 'r1', '--period', '4'],
    'cohort-migration': ['cohort-migration', '--run', '/tmp/x', '--period', '4'],
    'conditional-detail': ['conditional-detail', '--run', '/tmp/x', '--region', 'r1',
                           '--period', '4', '--kind', 'person'],
    'opaque-lineage': ['opaque-lineage', '--run', '/tmp/x', '--id', 'q1'],
    'opportunity-detail': ['opportunity-detail', '--run', '/tmp/x', '--id', 'q1'],
    'interpret': ['interpret', '--run', '/tmp/x', '--kind', 'k', '--id', 'q1',
                  '--field', 'f', '--value', 'v', '--evidence', 'e1'],
    'escalate': ['escalate', '--run', '/tmp/x', '--id', 'q1', '--reason', 'r'],
    'audit-origins': ['audit-origins', '--run', '/tmp/x'],
    'origin': ['origin', '--run', '/tmp/x', '--id', 'q1'],
    'events': ['events'],
    'phenomena': ['phenomena'],
    'life': ['life', '--actor', 'a1'],
    'replay-gates': ['replay-gates', '--run', '/tmp/x', '--out', '/tmp/y'],
    'session': ['session', '--run', '/tmp/x'],
    'resume': ['resume'],
    'batch-propose': ['batch-propose', '--run', '/tmp/x', '--file', '/tmp/f'],
    'batch-answer': ['batch-answer', '--run', '/tmp/x', '--file', '/tmp/f'],
    'generalize': ['generalize', '--run', '/tmp/x', '--innovation', 'i1', '--id', 'q1',
                   '--file', '/tmp/f', '--out', '/tmp/y'],
    'answer': ['answer', '--file', '/tmp/f'],
    'implement': ['implement', '--innovation', 'i1'],
    'review': ['review', '--file', '/tmp/f'],
    'pack': ['pack'],
    'emotions': ['emotions', '--actor', 'a1'],
}


def normalized_namespace(ns):
    text = json.dumps(vars(ns), sort_keys=True, default=str)
    return json.loads(text.replace(str(run.BASE), '<BASE>'))


class CommandTableTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = run.build_parser()
        # argparse derives prog from sys.argv[0]; pin it to the real CLI
        # form so help text is comparable outside `python run.py`.
        cls.parser.prog = 'run.py'
        action = next(a for a in cls.parser._actions
                      if isinstance(a, argparse._SubParsersAction))
        cls.choices = action.choices
        for name, sub in cls.choices.items():
            sub.prog = f'run.py {name}'

    def test_table_order_matches_golden(self):
        self.assertEqual([name for name, _ in run.COMMANDS], GOLDEN['commands'])
        self.assertEqual(sorted(self.choices), sorted(GOLDEN['commands']))

    def test_help_output_matches_golden(self):
        self.assertEqual(self.parser.format_help(), GOLDEN['help']['__top__']['stdout'])
        for name in GOLDEN['commands']:
            with self.subTest(command=name):
                self.assertEqual(self.choices[name].format_help(),
                                 GOLDEN['help'][name]['stdout'])

    def test_namespaces_match_golden(self):
        for name, argv in ARGV.items():
            with self.subTest(command=name):
                ns = self.parser.parse_args(argv)
                self.assertEqual(normalized_namespace(ns), GOLDEN['namespaces'][name])


if __name__ == '__main__':
    unittest.main()
