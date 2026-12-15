import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import gate_session


class GateSessionTests(unittest.TestCase):
    def test_reuse_reload_and_external_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'LATEST').write_text('one')
            (root/'plan.json').write_text(json.dumps({'target':4}))
            w={'period':4}
            with patch('run.load',return_value=(w,None)) as load, \
                 patch('run.advance',return_value=None), patch('run.gate',return_value='creation'), \
                 patch('evolution.verify'), patch('batch_creation.propose',return_value={'selected':{}}) as propose, \
                 patch('batch_creation.apply',return_value={'processed':0}) as apply:
                session=gate_session.Session(root)
                session.execute({'command':'resume'})
                session.execute({'command':'batch-propose','data':{}})
                session.execute({'command':'batch-answer','data':{}})
                self.assertEqual(load.call_count,1)
                self.assertIs(propose.call_args.args[1],w)
                self.assertIs(apply.call_args.args[1],w)
                session.execute({'command':'resume'})
                self.assertEqual(load.call_count,2)
                (root/'LATEST').write_text('two')
                with self.assertRaisesRegex(ValueError,'outside session'):
                    session.execute({'command':'resume'})
                with self.assertRaisesRegex(ValueError,'reopened'):
                    session.execute({'command':'resume'})

    def test_failure_drops_uncommitted_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'LATEST').write_text('one')
            with patch('run.load',return_value=({'period':4},None)), \
                 patch('batch_creation.propose',side_effect=ValueError('invalid')):
                session=gate_session.Session(root)
                with self.assertRaisesRegex(ValueError,'invalid'):
                    session.execute({'command':'batch-propose','data':{}})
                self.assertIsNone(session.w)
                self.assertEqual((root/'LATEST').read_text(),'one')


if __name__=='__main__':
    unittest.main()
