import copy,gzip,json,random,tempfile,unittest
from pathlib import Path
import adaptive,structural,semantics,dynamics,phenomena,causal_rules
class API:
    @staticmethod
    def live(a):return bool(a.get('alive',True))
    @staticmethod
    def clamp(x):return min(1,max(0,x))
    @staticmethod
    def log(w,kind,**kw):w.setdefault('log',[]).append((kind,kw))
    @staticmethod
    def rng(w,key):return random.Random(key)
    @staticmethod
    def stream_key(w,*p):return str(p)
def fixture():
    w=dict(period=1,actors={'a':{'location':'x','life':{'values':{'security':.5}},'preferences':{'learn':.6}}},requests=[dict(id='1:a',actor='a',period=1,status='pending',view={'knowledge':['a']})],pending_actors={'a':'1:a'})
    adaptive.configure(w);return w
class V60(unittest.TestCase):
    def test_immutable_snapshot(self):
        w=fixture()
        with tempfile.TemporaryDirectory() as d:
            adaptive.prepare(w,None,API,Path(d))
            q=w['requests'][0]
            assert q['origin_snapshot'];self.assertEqual(adaptive.origin(d,q)['period'],1)
            q['view']['knowledge'].append('later')
            with self.assertRaises(ValueError):adaptive.origin(d,q)
    def test_deadline_and_expiry(self):
        w=fixture()
        with tempfile.TemporaryDirectory() as d:
            adaptive.prepare(w,None,API,Path(d))
            q=w['requests'][0];q['status']='held';w['pending_actors'].clear()
            f=phenomena.state(w)['items'][q['provisional']]
            f['strength']=.01;f['status']='dormant';f['history']=[{'strength':.01},{'strength':.01}]
            w['period']=4
            self.assertEqual(adaptive.trigger(w,q),'expired')
            adaptive.prepare(w,None,API,Path(d))
            self.assertEqual(q['status'],'expired_uninterpreted')
    def test_surge_and_high_impact(self):
        w=fixture()
        with tempfile.TemporaryDirectory() as d:
            adaptive.prepare(w,None,API,Path(d))
            q=w['requests'][0];f=phenomena.state(w)['items'][q['provisional']]
            f['strength']=.75;self.assertEqual(adaptive.trigger(w,q),'high_impact')
            f['strength']=.4;f['history']=[{'strength':.1},{'strength':.4}]
            self.assertEqual(adaptive.trigger(w,q),'surge')
    def test_multiple_origins_same_actor(self):
        w=fixture();w['requests'].append(dict(id='2:a',actor='a',status='ready_semantic',period=2,view={}))
        w['requests'][0]['status']='ready_semantic';w['pending_actors'].clear()
        a=adaptive.activate(w);self.assertEqual(a['id'],'1:a')
        self.assertIsNone(adaptive.activate(w))
        a['status']='innovation';w['pending_actors'].clear()
        self.assertEqual(adaptive.activate(w)['id'],'2:a')
    def test_criterion(self):
        w=fixture();structural.ordinary(w,API,'a','norm','learn',.8,1)
        before=structural.bias(w,'a','learn');self.assertGreater(before,0)
        for i in range(20):structural.observe(w,API,'a','learn',0)
        self.assertLess(structural.bias(w,'a','learn'),before)
        self.assertAlmostEqual(structural.adjust_value(w,API,'a','security',.2),.2)
        structural.audit(w)
    def test_causal_rule(self):
        effects=[dict(op='define_criterion',key='new',activity='learn',weight=.8,initial=.7,label='test'),dict(op='adjust_value',field='security',value=-.1)]
        self.assertTrue(causal_rules.validate(dict(schema=2,rules=[dict(id='r',selector='origin',effects=effects,outcome=dict(effect=0,minimum=1))])))
    def test_partial_semantics(self):
        w=fixture();w['latent']={'entities':{'E':{'id':'E','events':['x']}}}
        before=copy.deepcopy(w['latent'])
        semantics.assign(w,'latent_entity','E','occupation','seller',['x'])
        self.assertEqual(w['latent'],before)
        self.assertNotIn('name',w['semantic_fields']['latent_entity:E'])
        with self.assertRaises(ValueError):semantics.assign(w,'latent_entity','E','occupation','other',['x'])
    def test_nonlinear_bounds(self):
        r=random.Random(42);values=[dynamics.magnitude(r) for i in range(10000)]
        self.assertGreater(max(values),.9)
        self.assertTrue(all(0<=dynamics.response(r,r.random(),r.random(),r.random())<=1 for i in range(1000)))
if __name__=='__main__':unittest.main()
