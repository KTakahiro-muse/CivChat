import unittest,tempfile
from pathlib import Path
import play,engine as e

class Live(unittest.TestCase):
    def test_gate(self):
        w=e.init(40001,1000)
        w.update(request=None,choices=[],reports=[],responses=[],runner='CivChatLive1')
        p=play.advance(w,None,None,'host')
        self.assertTrue(w['request'])
        with self.assertRaises(ValueError):play.advance(w,p,None,'host')
        with self.assertRaises(ValueError):play.resolve(w,dict(batch='wrong',defer='x'))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            play.commit(root,w,p)
            v,q=play.read(root)
            self.assertEqual(w['request'],v['request'])
            play.resolve(v,dict(batch=v['request']['batch'],defer='取引相手指定は未対応'))
            self.assertIsNone(v['request'])
            self.assertEqual(v['period'],1)
            play.advance(v,q,None,'host')
            self.assertEqual(v['period'],2)
