import unittest,tempfile
from pathlib import Path
import engine as e,causal_rules as cr,research_graph as rg,research_finance as rf,real_economy as re,event_journal as ej,play,reset_early
class Test58(unittest.TestCase):
    def test_causal_outcome(self):
        w=e.init(42,44);e.begin(w)
        rec={'id':'0:01','actor':'01','period':0};state={}
        spec={'schema':2,'state':{'n':{'initial':0,'min':0,'max':1,'scope':'rule'}},'rules':[{'id':'x','selector':'origin','effects':[{'op':'add_state','field':'n','value':1}],'outcome':{'effect':0,'minimum':1}}]}
        cr.validate(spec)
        for _ in range(2):cr.run(w,None,rec,state,e,spec)
        self.assertEqual(state['outcomes']['x']['achieved'],1)
        self.assertEqual(state['outcomes']['x']['failed'],1)
        self.assertEqual(state['values']['n'],1)
    def test_missing_dependency(self):
        w=e.init(42,44);w['innovations']=[];state={}
        cr.run(w,None,{'id':'0:01','actor':'01','period':0},state,e,{'requires':['0:02']})
        self.assertEqual(state,{})
    def test_research_evidence(self):
        lab={'tech':{k:0 for k in rg.DEFAULT}}
        rg.record(lab,'reach','observed');rg.record(lab,'reliability','no_record')
        self.assertEqual(rg.evidence(lab,'reach'),1)
        self.assertEqual(rg.evidence(lab,'resolution'),0)
        self.assertEqual(rg.evidence(lab,'reliability'),1)
        rg.consume(lab,'reach');self.assertEqual(rg.evidence(lab,'reach'),0)
    def test_fund(self):
        w=e.init(42,44);e.begin(w);lab={'spent':{}}
        before=sum(w['money'].values());rf.begin(w,e,lab)
        balance=e.amount(w,rf.ACCOUNT)
        self.assertGreater(balance,0)
        self.assertTrue(rf.spend(w,e,lab,1,'test'))
        self.assertFalse(rf.spend(w,e,lab,balance,'test'))
        self.assertEqual(sum(w['money'].values()),before)
    def test_distribution(self):
        self.assertEqual(sum(re.distribute(23,{'a':4,'b':7}).values()),23)
    def test_journal(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'run';reset_early.reset(root,actors=44)
            w,p=play.read(root)
            with ej.Capture(root,w,e) as j:
                e.log(w,'fixture',actor='01',_period=1)
                e.log(w,'fixture',actor='01',_period=2)
                w['period']=2;j.compact(w)
                j.publish('test_checkpoint',w)
            (root/'LATEST').write_text('test_checkpoint')
            self.assertEqual(len(ej.query(root,'fixture',1)['events']),1)
            self.assertEqual(w['event_archive']['removed'],1)
            ej.verify_archive(root,'test_checkpoint',w)
            with ej.Capture(root,w,e):
                e.log(w,'rollback',actor='01')
            self.assertEqual(ej.query(root,'rollback')['events'],[])
    def test_stream_isolation(self):
        w=e.init(42,44);v=e.init(42,44)
        self.assertEqual(e.stream_key(w,'target','01'),e.stream_key(v,'target','01'))
        e.stream_key(w,'unrelated','02')
        self.assertEqual(e.stream_key(w,'target','01'),e.stream_key(v,'target','01'))
