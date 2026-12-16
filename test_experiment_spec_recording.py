import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import experiment_spec
import run
from test_experiment_spec import sample


class ExperimentSpecRecording(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.branch = Path(directory) / 'branch'
        self.spec = Path(directory) / 'spec.json'
        experiment_spec.create(self.spec, sample())

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, str(run.BASE / 'run.py'), *map(str, args)],
                                cwd=run.BASE, capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr)
        return result

    def prepare(self, *args, code=0):
        return self.cli('advance', '--start', 'year0', '--out', self.branch,
                        '--years', '1', '--phase', 'off', '--prepare-only',
                        '--legacy-run', '--experimental', *args, code=code)

    def test_records_hash_and_reports_status(self):
        self.prepare('--experiment-spec', self.spec)
        digest = experiment_spec.spec_hash(experiment_spec.load(self.spec))
        world, _ = run.load(self.branch)
        self.assertEqual(world['experiment_spec_hash'], digest)
        result = self.cli('status', '--run', self.branch)
        self.assertEqual(json.loads(result.stdout)['experiment_spec_hash'], digest)

    def test_no_hash_without_spec(self):
        self.prepare()
        world, _ = run.load(self.branch)
        self.assertNotIn('experiment_spec_hash', world)

    def test_tampered_spec_fails_before_fork(self):
        stored = experiment_spec.load(self.spec)
        stored['question'] = 'Changed'
        self.spec.write_text(json.dumps(stored), encoding='utf-8')
        result = self.prepare('--experiment-spec', self.spec, code=2)
        self.assertIn('experiment spec is invalid', result.stderr)
        self.assertFalse(self.branch.exists())

    def test_reattach_same_spec_and_reject_different_spec(self):
        self.cli('advance', '--start', 'year0', '--out', self.branch, '--legacy-run',
                 '--seasons', '1', '--phase', 'off', '--experiment-spec', self.spec)
        world, _ = run.load(self.branch)
        digest = world['experiment_spec_hash']
        self.assertEqual(world['period'], 1)

        self.cli('advance', '--run', self.branch, '--seasons', '1',
                 '--experiment-spec', self.spec)
        world, _ = run.load(self.branch)
        self.assertEqual(world['period'], 2)
        self.assertEqual(world['experiment_spec_hash'], digest)

        other = self.spec.with_name('other.json')
        experiment_spec.create(other, dict(sample(), question='Another question'))
        marker = (self.branch / 'LATEST').read_bytes()
        result = self.cli('advance', '--run', self.branch, '--seasons', '1',
                          '--experiment-spec', other, code=2)
        self.assertIn('experiment spec hash differs', result.stderr)
        self.assertEqual((self.branch / 'LATEST').read_bytes(), marker)


if __name__ == '__main__':
    unittest.main()
