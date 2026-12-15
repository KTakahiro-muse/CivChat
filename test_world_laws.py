import copy,unittest
from unittest.mock import patch
import engine,world_laws as law,contracts,causal_rules as cr
from test_cumulative_emergence import Local

class API(Local):
    @staticmethod
    def rng(w,key):
        class Fixed:
            def random(self):return w.get('draw',.99)
        return Fixed()

def subjects():
    return dict(period=0,actors={'a':dict(type='person',age=40,location='x'),
        'b':dict(type='person',age=59,location='x'),
        'c':dict(type='person',age=30,location='y')},
        neighbors={'b':['a','c']},ties={'b:a':{'trust':.8},'a:b':{'trust':.6}},
        money={'a':1000,'b':0,'c':0},draw=.99)

class WorldLaws(unittest.TestCase):
    def test_public_and_unknown(self):
        w=subjects()
        self.assertIsNone(law.perception(w,'a'))
        self.assertIsNone(cr.read(w,{}, {},{},API,'a','perceived_remaining_years'))
        law.configure(w,'fixed:60')
        self.assertEqual(law.read(w,'b','perceived_remaining_years'),1)
        self.assertEqual(law.read(w,'b','mortality_confidence'),1)
        with self.assertRaises(ValueError):law.configure(w,'fixed:61')
        law.audit(w)
        w['world_laws']['version']=2
        with self.assertRaises(ValueError):law.audit(w)

    def test_observed_local_and_frozen(self):
        w=subjects();law.configure(w,'fixed:60','observed')
        self.assertIsNone(law.perception(w,'a')['hypothesized_age'])
        w['actors']['b']['age']=62
        for i in range(3):law.observe_death(w,API,'b',{'id':i,'period':1})
        v=law.perception(w,'a')
        self.assertEqual(v['hypothesized_age'],62) # not the true hidden law
        self.assertLess(v['confidence'],1)
        self.assertIsNone(law.perception(w,'c')['hypothesized_age'])
        w['actors']['b']['age']=53
        for i in range(4,16):law.observe_death(w,API,'b',{'id':i,'period':1})
        self.assertEqual(len(w['actors']['a']['mortality_observations']),12)
        self.assertEqual(v['hypothesized_age'],62)
        self.assertEqual(len(v['observations']),3)

    def test_report_transmission_no_duplicate(self):
        w=subjects();law.configure(w,'fixed:60','observed')
        law.observe_death(w,API,'b',{'id':7,'period':1})
        w['ties']['c:a']={'trust':1};w['draw']=0.
        law.contact(w,API,'a','c');law.contact(w,API,'a','c')
        rows=w['actors']['c']['mortality_observations']
        self.assertEqual(len(rows),1)
        self.assertEqual((rows[0]['event'],rows[0]['witness'],rows[0]['via']),(7,'a','a'))
        self.assertEqual(len(w['log']),1)

    def test_loan_refusal_not_physical_prohibition(self):
        w=subjects();law.configure(w,'fixed:60','public',True)
        w['draw']=0.
        self.assertFalse(contracts.cash_loan(w,API,'a','b',100,term=5))
        self.assertEqual(w['money']['a'],1000)
        self.assertFalse(w['log'][-1][1]['accepted'])
        w['draw']=.99
        self.assertTrue(contracts.cash_loan(w,API,'a','b',100,term=5))
        self.assertEqual(w['money']['a'],900)
        w=subjects();law.configure(w,'fixed:60','public',True);w['draw']=0.
        self.assertTrue(contracts.cash_loan(w,API,'a','b',100,term=3)) # due <= death boundary
        self.assertFalse(any(kind=='contract_horizon_assessed' for kind,_ in w['log']))

    def test_disabled_loan_and_unknown_knowledge(self):
        for token in (None,'fixed:60','ordinary'):
            w=subjects();w['draw']=0.
            if token:law.configure(w,token,'observed',True)
            self.assertTrue(contracts.cash_loan(w,API,'a','b',100,term=5))
            self.assertFalse(any(kind=='contract_horizon_assessed' for kind,_ in w['log']))

    def test_actual_annual_fixed_mortality(self):
        w=engine.init(40001,44,'full');w['actors']['01']['age']=59;law.configure(w,'fixed:60','observed')
        p=None
        for i in range(4):p,_=engine.step(w,p,novelty=False)
        deaths=[x for x in w['events'] if x['kind']=='death']
        self.assertTrue(deaths)
        self.assertTrue(all(x['age']>=60 and 'child' not in x for x in deaths))
        self.assertTrue(all(a['age']<60 for a in w['actors'].values() if a['type']=='person' and engine.live(a)))
        self.assertEqual(w['period'],4)
        engine.audit(w,p)

    def test_schema_predicates(self):
        s=dict(schema=2,rules=[dict(id='r',selector='origin',
          conditions=[dict(field='perceived_remaining_years',op='<=',value=3)],
          effects=[dict(op='adjust_preference',field='learn',value=.1)],
          outcome=dict(effect=0,minimum=.01))])
        self.assertTrue(cr.validate(s))

if __name__=='__main__':unittest.main()
