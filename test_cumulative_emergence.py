import copy,random,tempfile,unittest
from pathlib import Path
import adaptive,emergence,phenomena,batch_creation,structural
from test_v60 import API,fixture

class Local(API):
    BG='BACKGROUND'
    @staticmethod
    def amount(w,k):return w['money'][k]
    @staticmethod
    def pay(w,k,j,c,reason):
        if w['money'][k]<c:return False
        w['money'][k]-=c;w['money'][j]+=c;return True

def spec():
    return dict(schema=2,rules=[dict(id='r',selector='origin',hours=1,cents=3,
        conditions=[dict(field='preference:learn',op='<',value=.7)],
        effects=[dict(op='adjust_preference',field='learn',value=.2)],
        outcome=dict(effect=0,minimum=.19))])

class Cumulative(unittest.TestCase):
    def test_retains_quiet_ideas(self):
        w=fixture();emergence.configure(w)
        with tempfile.TemporaryDirectory() as d:
            adaptive.prepare(w,None,API,Path(d))
            q=w['requests'][0];f=phenomena.state(w)['items'][q['provisional']]
            f['strength']=.85
            self.assertIsNone(adaptive.trigger(w,q))
            f['status']='extinct';f['members']={};w['period']=4
            self.assertEqual(adaptive.trigger(w,q),'deadline')
            adaptive.prepare(w,None,API,Path(d))
            self.assertEqual(q['status'],'pending')
    def test_reviewed_failed_mechanism_runs_in_new_world(self):
        old=fixture();old['innovations']=[dict(id='1:a',status='implemented',sha256='a'*64,state=dict(attempts=2,successes=0))]
        entry=emergence.generalize(old,'1:a','prior_attempt',spec())
        new=fixture();new['actors']={'b':dict(hours=10,preferences={'learn':.3},location='x')};new['money']={'b':10,Local.BG:0};new['neighbors']={};new['ties']={}
        emergence.configure(new,dict(version=1,mechanisms=[entry]))
        self.assertEqual(new['mechanism_stats'],{})
        emergence.run(new,Local)
        self.assertAlmostEqual(new['actors']['b']['preferences']['learn'],.5)
        self.assertEqual(new['money']['b'],7)
        self.assertEqual(new['mechanism_stats']['prior_attempt'],dict(attempts=1,successes=1,failures=0))
        self.assertEqual(new['log'][-1][1]['actor'],'b')
        self.assertEqual(old['innovations'][0]['state']['successes'],0)
    def test_no_historical_dependencies(self):
        old=fixture();old['innovations']=[dict(id='1:a',status='implemented',sha256='a'*64,state=dict(attempts=1,successes=1))]
        s=spec();s['requires']=['1:a']
        with self.assertRaises(ValueError):emergence.generalize(old,'1:a','bad',s)
    def test_independent_non_genius_opportunities(self):
        w=fixture();w['actors']={str(i):{'memories':[{'activity':'work','reward':0,'period':1}]} for i in range(2000)};w['pending_actors']={}
        ids=list(w['actors']);a=emergence.opportunities(w,API,ids)
        self.assertGreater(len(a),0);self.assertLess(len(a),100)
        self.assertEqual(a,emergence.opportunities(w,API,list(reversed(ids))))
        self.assertEqual(emergence.vector(a[0][1]),{'drive':-1})
    def test_batch_validation(self):
        batch_creation.validate_answer({'answer':dict(name='x',idea='y',circumstances='z'),'record_only':'not executable'})
        batch_creation.validate_answer({'answer':dict(name='x',idea='y',circumstances='z'),'rule':spec()})
        with self.assertRaises(ValueError):batch_creation.validate_answer({'answer':dict(name='x',idea='y',circumstances='z'),'rule':{},'record_only':'x'})
    def test_parent_culture_has_source(self):
        w=fixture();w['actors']['a']['life']['beliefs']={}
        w['actors']['a']['parents']=['p']
        w['actors']['p']={'life':{'beliefs':{str(i):dict(confidence=1,origin='r') for i in range(10)}}}
        emergence.configure(w)
        emergence.inherit_culture(w,API,'a')
        beliefs=w['actors']['a']['life']['beliefs']
        self.assertGreater(len(beliefs),0)
        self.assertTrue(all(b['source']=='p' and b['confidence']==.55 for b in beliefs.values()))
    def test_fork_copy_is_independent(self):
        import run
        with tempfile.TemporaryDirectory() as d:
            src,dst=Path(d)/'a',Path(d)/'b'
            src.write_bytes(b'original')
            run.clone_file(src,dst)
            dst.write_bytes(b'changed')
            self.assertEqual(src.read_bytes(),b'original')
