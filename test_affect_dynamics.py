import unittest,copy,tempfile
from pathlib import Path
import affect_dynamics as d,emotions as em,engine as e,play
from reset_early import reset
class Feedback(unittest.TestCase):
    def test_mapping_and_decay(self):
        self.assertEqual(set(em.ALL),set(d.VECTORS))
        w=e.init(1,100);w.update(emotion_version=1,affect_dynamics_version=1)
        k='01';row=dict(actor=k,id='test',emotion='怒り',intensity=1.,context={},interpretation=None,sampling_slot='context_outlier')
        d.ingest(w,row);v=d.snapshot(w,k)
        self.assertGreater(v['friction'],0);self.assertLess(d.acceptance_bias(v),0)
        self.assertIsNone(row['interpretation'])
        d.consume(w,k);self.assertAlmostEqual(d.snapshot(w,k)['friction'],v['friction']*.91)
        w['period']+=1;self.assertAlmostEqual(d.snapshot(w,k)['friction'],v['friction']*.91*.48)
    def test_context_does_not_change_effect(self):
        a=e.init(1,100);a.update(emotion_version=1,affect_dynamics_version=1);b=copy.deepcopy(a)
        r=dict(actor='01',id='test',emotion='喜び',intensity=.8,context={'kind':'birth'},interpretation=None)
        d.ingest(a,r);r['context']['kind']='cut_expense';d.ingest(b,r)
        self.assertEqual(d.snapshot(a,'01'),d.snapshot(b,'01'))
        c=copy.deepcopy(a);before=d.snapshot(c,'01')
        r['context']['awareness']='unverified';d.ingest(c,r);self.assertEqual(before,d.snapshot(c,'01'))
    def test_integrated(self):
        with tempfile.TemporaryDirectory() as t:
            w=reset(Path(t)/'a',actors=100);off=copy.deepcopy(w);off['affect_dynamics_version']=0
            p=play.advance(w,None,None,'host');q=play.advance(off,None,None,'host')
            a=w['reports'][-1]['affect']['effects']['counts']
            self.assertTrue(a);self.assertFalse(off['reports'][-1]['affect']['effects']['counts'])
            self.assertTrue(all(x['interpretation'] is None for h in w['emotion_records'].values() for x in h))
            e.audit(w,p);e.audit(off,q)
if __name__=='__main__':unittest.main()
