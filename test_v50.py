import unittest,copy
from fractions import Fraction as F
from dataclasses import replace
import engine as e,development_cycle as c,names,civil_life as life,mining_lab as ml,future_resources as fr
from physics.engine import Engine,Device,Branch,Target,Source,Record,Condition
class NextEngine(unittest.TestCase):
    def test_cycle(self):
        w={'period':56};c.configure(w)
        self.assertEqual(c.phase(w),'off')
        w['period']=96;self.assertEqual(c.phase(w),'on');self.assertTrue(c.due(w))
        c.review(w,dict(period=96,expert='test',findings=['check'],changes=[]));self.assertFalse(c.due(w))
        w['period']=136;self.assertEqual(c.phase(w),'off')
    def test_names(self):
        w=e.init(123,100);w['civil_life_version']=1;e.begin(w);life.start(w,e)
        k=next(k for k in w['actors'] if k.startswith('N') and w['actors'][k]['type']=='person')
        a=w['actors'][k];self.assertNotIn(k,a['name']);self.assertIn('identity',a)
        original=w['actors']['01']['name'];self.assertEqual(original,'エリオ・ヴァルド')
        n,i=names.choose(w,e.site_region(w,a['location']),e.rng(w,'test-name'),[k])
        self.assertIn('・',n);self.assertIn(i['faith'],names.LIB['religions'])
    def test_second_prototype(self):
        import early_mining,tempfile
        p,r,t=early_mining.example(77)
        self.assertEqual(p.ticks_per_hour,3600);self.assertEqual(p.devices["D001"].horizon,5)
        self.assertEqual(p.devices["D001"].max_chars,1)
        if r.status=="observed":self.assertNotEqual(r.text,p._actual[t].text)
        with tempfile.TemporaryDirectory() as path:
            p.export(path);q=Engine.load(path);self.assertEqual(q.ticks_per_hour,3600);q.audit()
    def test_long_range_physics(self):
        t=Target(120,'A','test')
        bs=[Branch(str(i),F(1,2),{t:Record(str(i),str(i))},{str(i):Source(str(i),'experience',120,str(i))}) for i in (0,1)]
        d=Device('D','09',('01',),horizon=144,B=1,pre_fault=F(0),reader_fault=F(0),serious_fault=F(0))
        p=Engine(bs,[d],{'09':100},77)
        r=p.observe('D','01','09',Condition(t,1));self.assertEqual(r.status,'observed')
        p.advance(120);self.assertNotEqual(p._actual[t].text,r.text);p.audit()
        self.assertGreater(ml.quote(d,{'efficiency':0},144,8)[0],ml.quote(d,{'efficiency':0},72,8)[0])
    def test_ordinary_future_commit(self):
        w=e.init(123,44);w['civil_life_version']=1;w['reform_version']=1;e.begin(w);life.start(w,e)
        site=w['actors']['09']['location'];owner='09';k='01'
        ids=[x for x in w['site_members'][site] if x not in (owner,k) and w['actors'][x]['type']=='person']
        s,b=ids[:2];e.relation(w,s,b);e.relation(w,b,s)
        w['actors'][b]['arrears']=0;e.pay(w,e.BG,b,500000,'test funds')
        oid=e.make(w,s,'creative_work','fixture',1,100)
        w['mining_lab']=dict(tech={'efficiency':0},maintained={'D':0},spent={})
        w['device'].setdefault('new_original_records',[]);w['device'].setdefault('new_removed_classes',[])
        t=Target(1,site,'prior');p=Engine([Branch('p',F(1),{t:Record('prior','prior')},{'prior':Source('prior','experience',1,'prior')})],[Device('D',owner,(k,),B=3,pre_fault=F(0),reader_fault=F(0),serious_fault=F(0))],{owner:100},42)
        p.advance(1);e.pay(w,e.BG,owner,10000000,'test funds')
        fr.run(w,p,e)
        r=w['future_resource_history'][-1];self.assertEqual(r['status'],'observed')
        self.assertNotEqual(r['observed'],r['actual'][:2]);self.assertEqual(r['settled'],r['actual'].startswith('成立'));p.audit()
        self.assertEqual(sum(w['money'].values()),w['money_initial'])
if __name__=='__main__':unittest.main()
