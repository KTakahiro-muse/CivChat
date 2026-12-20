import unittest
import engine as e
import society as s
import shock

class Sector(unittest.TestCase):
    def test_lag(self):
        d=shock.compare(40002,44)
        c,t=d['control'],d['shortage']
        for delay,k in enumerate(['fuel','transport','food']):
            if delay:self.assertEqual(c[0][k],t[0][k])
            self.assertGreater(t[delay][k],c[delay][k])
        self.assertLess(t[-1]['fuel']-c[-1]['fuel'],t[3]['fuel']-c[3]['fuel'])

    def test_fixed_demand_lag(self):
        import sectors,copy
        w=e.init(42,44);e.begin(w)
        r='ネルヴァ';m=w['markets'][r];m['demand']=m['capacity']
        u=copy.deepcopy(m)
        for i in range(3):
            w['supply_factors']={}
            sectors.update(w,r,m)
            w['supply_factors']={r:{'fuel':.5}}
            sectors.update(w,r,u)
            for delay,k in enumerate(['fuel','transport','food']):
                x,y=m['industries'][k]['price'],u['industries'][k]['price']
                if i<delay:self.assertEqual(x,y)
                else:self.assertGreater(y,x)

    def test_lineage(self):
        w=e.init(42,44);e.begin(w)
        a=w['actors']['02'];a['skills']['research']=1
        for i in range(5):
            if i==2:w['markets'][a['market']]['industries']['fuel']['price']=1.5
            oid=e.make(w,'02','research_report','研究',1,1)
            s.research(w,'02',oid,e.log)
        self.assertEqual(w['methods'][oid]['saving'],1)
        self.assertEqual(w['methods'][oid]['output'],1)
        self.assertEqual(w['methods'][w['methods'][oid]['parent']]['branch'],'output')
        e.audit(w)

    def test_frozen_history(self):
        w=e.init(1,44);e.step(w)
        key='ネルヴァ'
        v=w['market_history'][0][key]['industries']['food']['price']
        w['markets'][key]['industries']['food']['price']=2
        self.assertEqual(w['market_history'][0][key]['industries']['food']['price'],v)

class FoodPressure(unittest.TestCase):
    def test_shortfall_factors(self):
        import sectors
        w={'markets':{'A':{'industries':{'food':{'supply':1.}}}},'food_pressure':1}
        self.assertEqual((sectors.shortfall(w,'A'),sectors.death_factor(w,'A'),sectors.birth_factor(w,'A')),(0.,1.,1.))
        w['markets']['A']['industries']['food']['supply']=.7
        self.assertAlmostEqual(sectors.shortfall(w,'A'),.3);self.assertAlmostEqual(sectors.death_factor(w,'A'),1.6);self.assertAlmostEqual(sectors.birth_factor(w,'A'),.55)
        w.pop('food_pressure');self.assertEqual((sectors.death_factor(w,'A'),sectors.birth_factor(w,'A')),(1.,1.))
        self.assertEqual(sectors.shortfall({},'A'),0.)

    def test_shortfall_zero_supply_with_established_ref(self):
        import sectors
        w={'markets':{'A':{'industries':{'food':{'supply':0.}}}},'food_pressure':1,'food_supply_ref':{'A':1.}}
        self.assertEqual(sectors.shortfall(w,'A'),1.)
        self.assertEqual(sectors.death_factor(w,'A'),3.);self.assertAlmostEqual(sectors.birth_factor(w,'A'),.1)
        self.assertEqual(w['food_supply_ref'],{'A':1.})

    def test_shortfall_zero_supply_without_ref(self):
        import sectors
        # s=0 before any positive observation: full shortfall, and 0 is not registered as the reference.
        w={'markets':{'A':{'industries':{'food':{'supply':0.}}}},'food_pressure':1}
        self.assertEqual(sectors.shortfall(w,'A'),1.)
        self.assertNotIn('A',w.get('food_supply_ref',{}))
        # The first positive observation then becomes the reference, with no shortfall.
        w['markets']['A']['industries']['food']['supply']=.8
        self.assertEqual(sectors.shortfall(w,'A'),0.)
        self.assertEqual(w['food_supply_ref'],{'A':.8})
        w['markets']['A']['industries']['food']['supply']=.4
        self.assertAlmostEqual(sectors.shortfall(w,'A'),.5)

    def test_shortfall_stored_zero_ref_counts_as_unset(self):
        import sectors
        # A ref of 0 stored by an old save / external edit must not divide: s=0 is a full
        # shortfall, and the first positive observation replaces it as the reference.
        w={'markets':{'A':{'industries':{'food':{'supply':0.}}}},'food_pressure':1,'food_supply_ref':{'A':0.}}
        self.assertEqual(sectors.shortfall(w,'A'),1.)
        w['markets']['A']['industries']['food']['supply']=.9
        self.assertEqual(sectors.shortfall(w,'A'),0.)
        self.assertEqual(w['food_supply_ref'],{'A':.9})

    def test_shortfall_missing_supply_is_zero(self):
        import sectors
        self.assertEqual(sectors.shortfall({},'A'),0.)
        self.assertEqual(sectors.shortfall({'markets':{'A':{'industries':{'food':{}}}}},'A'),0.)
        self.assertEqual(sectors.shortfall({'markets':{'A':{'industries':{'food':{'supply':None}}}}},'A'),0.)
