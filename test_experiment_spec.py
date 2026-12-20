import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import experiment_spec as module


def sample():
    return {'version': 1, 'kind': 'verification', 'question': 'Why?',
            'hypotheses': [{'id': 'h1', 'statement': 'Yes', 'predictions': ['Outcome'],
                            'free_parameters': []}],
            'agreement_level': 'L1', 'evaluation_patterns': ['Pattern'],
            'data_split': {'tuning': 'A', 'selection': 'B', 'final': 'C', 'disclosure': 'D'},
            'run_plan': {'conditions': ['A'], 'seed_selection': 'Fixed', 'repetitions': 1,
                         'stopping_rule': 'Done'},
            'sensitivity': {'variables': [{'name': 'x', 'range': '0 to 1'}]}}


class ExperimentSpecTests(unittest.TestCase):
    def test_round_trip_and_overwrite(self):
        spec = sample()
        self.assertEqual(module.validate(spec), [])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'spec.json'
            digest = module.create(path, spec)
            self.assertEqual(module.load(path), dict(spec, spec_hash=digest))
            self.assertTrue(module.verify(path))
            with self.assertRaises(FileExistsError):
                module.create(path, spec)
            stored = module.load(path)
            stored['question'] = 'Changed'
            path.write_text(json.dumps(stored), encoding='utf-8')
            self.assertFalse(module.verify(path))

    def test_evaluation_window_validation(self):
        spec = sample()
        spec['evaluation_window'] = {'boundary': 10, 'horizon': 12}
        self.assertEqual(module.validate(spec), [])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'spec.json'
            digest = module.create(path, spec)
            self.assertTrue(module.verify(path))
            stored = module.load(path)
            stored['evaluation_window']['horizon'] = 13
            path.write_text(json.dumps(stored), encoding='utf-8')
            self.assertFalse(module.verify(path))
            self.assertEqual(module.load(path)['spec_hash'], digest)
        for window in [{'boundary': 12, 'horizon': 12},
                       {'boundary': 12, 'horizon': 11},
                       {'boundary': '10', 'horizon': 12},
                       {'boundary': 10},
                       {'boundary': -1, 'horizon': 12},
                       {'boundary': True, 'horizon': 12},
                       'soon']:
            spec = sample()
            spec['evaluation_window'] = window
            with self.subTest(window=window):
                self.assertTrue(module.validate(spec))

    def test_hash_order(self):
        spec = sample()
        self.assertEqual(module.spec_hash(spec), module.spec_hash(dict(reversed(list(spec.items())))))

    def test_invalid(self):
        cases = []
        spec = sample(); del spec['question']; cases.append(spec)
        for key, value in [('version', 2), ('kind', 'other'), ('agreement_level', 'L6'), ('question', '')]:
            spec = sample(); spec[key] = value; cases.append(spec)
        spec = sample(); spec['hypotheses'].append(copy.deepcopy(spec['hypotheses'][0])); cases.append(spec)
        spec = sample(); spec['hypotheses'][0]['predictions'] = []; cases.append(spec)
        for value in (0, True):
            spec = sample(); spec['run_plan']['repetitions'] = value; cases.append(spec)
        for spec in cases:
            with self.subTest(spec=spec):
                self.assertTrue(module.validate(spec))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / 'draft.json'
            path = Path(tmp) / 'spec.json'
            draft.write_text(json.dumps(sample()), encoding='utf-8')
            create = subprocess.run([sys.executable, '-m', 'experiment_spec', 'create', str(draft), str(path)], capture_output=True, text=True)
            self.assertEqual(create.returncode, 0, create.stderr)
            verify = subprocess.run([sys.executable, '-m', 'experiment_spec', 'verify', str(path)], capture_output=True, text=True)
            self.assertEqual(verify.returncode, 0, verify.stderr)
            self.assertTrue(verify.stdout.startswith('OK '))


if __name__ == '__main__':
    unittest.main()
