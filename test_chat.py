import unittest
import chat,engine as e
class Test(unittest.TestCase):
    def setUp(self):
        self.w=e.init(40001)
        e.step(self.w)
        self.q=self.w['requests'][0]
    def test_guard(self):
        self.w['money'][self.q['actor']]=0
        self.assertEqual(chat.decide(self.w,self.q,None)['choice'],'hold')
    def test_rule(self):
        d=chat.decide(self.w,self.q,None)
        self.assertIn(d['source'],('guard','rule'))
        self.assertEqual(d['votes'],[])
        self.assertIn(d['choice'],d['allowed'])
    def test_no_external_inference(self):
        with self.assertRaises(ValueError):
            chat.decide(self.w,self.q,1)
