import unittest,copy
import emotions as em,engine as e,play
from reset_early import reset
from pathlib import Path
import tempfile
class Affect(unittest.TestCase):
    def test_population_sampling(self):
        w=e.init(74,100);w['emotion_version']=1
        k=next(k for k,a in w['actors'].items() if a['type']=='person')
        for _ in range(3000):e.log(w,'birth',actor=k)
        rows=w['emotion_records'][k]
        rare=[x for x in rows if x['sampling_slot']!='ordinary']
        self.assertGreater(len(rare),0);self.assertTrue(.025<len(rare)/len(rows)<.08)
        for x in rows:
            self.assertIsNone(x['interpretation'])
            if x['sampling_slot']=='context_outlier':self.assertNotIn(x['emotion'],em.PALETTES['birth'])
        self.assertEqual(w['event_seq'],3000)
        self.assertEqual(len(em.history(w,k,12)),12)
    def test_simulation_equivalence(self):
        # Scope of this equivalence: both worlds run with the affect
        # dynamics disabled (affect_dynamics_version=0), so this only
        # shows that emotion *records* do not feed back when the
        # dynamics are off. With the dynamics on, observe() generates
        # rows and ingest() updates the causal state (see the emotions
        # module docstring), so this test must not be cited as evidence
        # that the affect system as a whole is observation-only.
        with tempfile.TemporaryDirectory() as t:
            w=reset(Path(t)/'a',actors=100)
            w['affect_dynamics_version']=0;off=copy.deepcopy(w);off['emotion_version']=0
            p=play.advance(w,None,None,'host');q=play.advance(off,None,None,'host')
            for key in ('actors','money','objects','event_seq','event_counts','events','requests','ties','children','mining_lab','physics_meta'):
                self.assertEqual(w[key],off[key],key)
            self.assertEqual(p.audit(),q.audit())
            self.assertGreater(w['reports'][-1]['affect']['total'],0)
            self.assertEqual(off['emotion_records'],{})
    def test_nonperson_dead_and_unlogged(self):
        w=e.init(77,100,log_mode='summary');w['emotion_version']=1
        k='01';w['actors'][k]['alive']=False
        for _ in range(100):e.log(w,'life_choice',actor=k,success=True)
        self.assertFalse(w.get('emotion_records'))
        w['actors'][k]['alive']=True
        for _ in range(100):e.log(w,'life_choice',actor=k,success=True)
        self.assertTrue(w['emotion_records'][k]);self.assertEqual(w['events'],[])
if __name__=='__main__':unittest.main()
