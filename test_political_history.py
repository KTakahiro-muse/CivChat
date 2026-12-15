import copy
import unittest
from unittest.mock import patch

import engine
import political_history as politics
import society

class Fixed:
    def random(self): return 0.
    def uniform(self,a,b): return (a+b)/2

class PoliticalHistory(unittest.TestCase):
    def world(self):
        w=engine.init(42,44,'full')
        politics.configure(w)
        engine.begin(w)
        return w

    def test_scope_and_disabled(self):
        w=engine.init(42,44,'full')
        self.assertIs(politics.routes(w),w['routes'])
        self.assertEqual(politics.postal_price(w,'x','y'),100)
        politics.audit(w)
        politics.configure(w)
        self.assertEqual(set(w['political_history']['governments']),set(politics.GOVERNMENTS))
        self.assertEqual(len(w['political_history']['relations']),3)
        before=copy.deepcopy(w['political_history'])
        politics.configure(w)
        self.assertEqual(before,w['political_history'])

    def test_conflict_changes_transport_and_accounts(self):
        w=self.world();s=w['political_history'];key=politics.pair('リュセ','ネルヴァ')
        edge=politics.pair('リュセ市','ヴァルノ王都')
        original=copy.deepcopy(w['routes']);cash=sum(w['money'].values())
        rel=s['relations'][key];rel['state']='war'
        politics.start(w,engine)
        route=next(t for t in politics.routes(w) if politics.route_key(t)==edge)
        self.assertEqual(route['political_state'],'war')
        self.assertNotIn('郵便あり',route['communication'])
        self.assertLess(route['capacity_factor'],.21)
        self.assertGreater(route['days'],original[0]['days'])
        self.assertGreater(route['fare'],original[0]['fare'])
        self.assertGreater(rel['expenditure'],0)
        self.assertEqual(sum(w['money'].values()),cash)
        self.assertEqual(w['routes'],original)
        # Neutral routes may carry rerouted mail; war is not universal isolation.
        price=politics.postal_price(w,'リュセ市','ヴァルノ王都')
        self.assertTrue(price is None or price>=100)
        politics.audit(w)

    def test_trade_capacity_affects_actual_clear(self):
        w=self.world()
        for r,m in w['markets'].items():
            m.update(capacity=10000,expenses=1000,spent=0,output=8000)
        w['markets']['リュセ']['output']=40000
        w['markets']['ネルヴァ']['output']=0
        a=copy.deepcopy(w);b=copy.deepcopy(w)
        key=politics.pair('リュセ','ネルヴァ')
        b['political_history']['relations'][key]['state']='war'
        politics.transport_view(b)
        for x in (a,b):society.clear(x,engine.log)
        def flow(x):return sum(t['volume'] for t in x['season_trade_flows'] if politics.pair(t['origin'],t['destination'])==key)
        self.assertGreater(flow(a),0);self.assertLess(flow(b),flow(a))

    def test_severe_opposition_changes_relief_rule(self):
        w=self.world();r='リュセ';s=w['political_history'];g=s['governments'][r]
        people=[k for k,a in w['actors'].items() if a['type']=='person' and a['market']==r]
        self.assertTrue(people)
        g.update(legitimacy=.1,pressure_seasons=5)
        w['period']=20;prior=copy.deepcopy(w['policies'])
        evidence=politics.evidence(w,engine)
        evidence[r].update(adults=len(people),arrears_or_low_cash=len(people),food_shortfall=1.,opposition=people)
        with patch.object(politics,'evidence',return_value=evidence),patch.object(engine,'rng',return_value=Fixed()):
            politics.finish(w,engine)
        self.assertEqual(g['epoch'],1)
        self.assertNotEqual(w['policies'][r],prior[r])
        self.assertTrue(all(w['policies'][k]==v for k,v in prior.items() if k!=r))
        self.assertTrue(any(e['kind']=='political_revolution' for e in w['events']))

    def test_war_truce_and_resume(self):
        w=self.world();s=w['political_history'];key=politics.pair('リュセ','ネルヴァ')
        w['period']=20;rel=s['relations'][key];rel.update(state='dispute',tension=.9,since=1)
        with patch.object(engine,'rng',return_value=Fixed()):
            politics.finish(w,engine)
            self.assertEqual(rel['state'],'war')
            w['period']=26;politics.finish(w,engine)
            self.assertEqual(rel['state'],'truce')
        # Clone state must continue deterministically.
        left=engine.init(42,44,'full');politics.configure(left);right=copy.deepcopy(left)
        for v in (left,right):
            ph=None
            for _ in range(4):ph,_=engine.step(v,ph,novelty=False)
            engine.audit(v,ph)
        self.assertEqual(left['political_history'],right['political_history'])
        self.assertEqual(left['money'],right['money'])
