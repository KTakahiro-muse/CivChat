import unittest
from pathlib import Path
import engine as e
import attribution,contracts,early_mining,background
from physics.engine import Device

class Regression57(unittest.TestCase):
    def test_targeted_affect(self):
        w={'period':1,'attributions':{'a':{'actor:b':{'vector':[1]*7,'last':1},'actor:c':{'vector':[-1]*7,'last':1}}}}
        self.assertGreater(attribution.bias(w,'a',peer='b')['social'],0)
        self.assertLess(attribution.bias(w,'a',peer='c')['social'],0)
        self.assertEqual(attribution.bias(w,'a')['social'],0)
    def test_family_and_loan(self):
        w=e.init(42,44);e.begin(w)
        self.assertEqual(w['actors']['01']['spouse'],'S01')
        self.assertEqual(w['actors']['S01']['spouse'],'01')
        self.assertTrue(any(set(c['parents'])=={'01','S01'} and c['age']==12 for c in w['children'].values()))
        oid=e.make(w,'01','equipment','fixture',1,100)
        e.relation(w,'02','01')['trust']=.8
        self.assertTrue(contracts.issue(w,e,'01','02',oid,'loan'))
        self.assertEqual(w['objects'][oid]['units'],0)
        self.assertEqual(w['actors']['02']['borrowed_equipment'][oid],1)
        w['period']=1;contracts.settle(w,e)
        self.assertEqual(w['objects'][oid]['units'],1)
        self.assertEqual(w['actors']['02']['borrowed_equipment'][oid],0)
        self.assertEqual(w['contracts']['C1']['status'],'returned')
    def test_credit_sale(self):
        w=e.init(42,44);e.begin(w)
        oid=e.make(w,'01','creative_work','fixture',1,100)
        e.relation(w,'02','01')['trust']=.8
        before=e.amount(w,'01')
        self.assertTrue(contracts.issue(w,e,'01','02',oid,'credit_sale'))
        self.assertEqual(e.amount(w,'01'),before)
        w['period']=1;contracts.settle(w,e)
        self.assertEqual(e.amount(w,'01'),before+100)
        self.assertEqual(w['contracts']['C1']['status'],'paid')
        e.audit(w)
    def test_budget(self):
        w=e.init(42,44);e.begin(w)
        row=w['background_purchase_budget']['regions'][w['actors']['01']['market']]
        row['remaining']=123
        self.assertEqual(background.purchase(w,e,'01',200,'fixture',unit=10),120)
        self.assertEqual(row['remaining'],3)
        self.assertEqual(row['unfunded'],80)
    def test_exact_visible_marks_and_axis(self):
        d=Device('d','09',('01',),max_chars=5)
        self.assertEqual(early_mining.benchmark_chars(d,4,0),5)
        self.assertEqual(2**early_mining.benchmark_chars(d,4,0),32)
        lab=dict(tech={k:0 for k in ('reach','resolution','capacity','efficiency','reliability')},trials=[],upgrades=[],research_priorities={'resolution':2})
        self.assertEqual(early_mining.choose_axis(lab,0,120000),'resolution')
    def test_event_period(self):
        w=e.init(42,44);w['period']=4
        e.log(w,'novelty_request',actor='01',_period=4)
        self.assertEqual(w['annual_counts']['1']['novelty_request'],1)
        self.assertEqual(w['events'][-1]['period'],4)
