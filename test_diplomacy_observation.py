import copy
import unittest
from unittest.mock import patch

import diplomacy
import engine
import observation
import political_history as politics
import real_economy

A,B='リュセ','オルシア'
KEY=diplomacy.key(A,B)

class Fixed:
    def random(self):return 0.
    def uniform(self,a,b):return (a+b)/2

class Negotiation(unittest.TestCase):
    def world(self):
        w=engine.init(42,44,'full');politics.configure(w);diplomacy.configure(w);engine.begin(w)
        return w

    def evidence(self,w,surplus):
        w['market_history']=[{A:{'real_flows':{'food':{'consumed':100,'unmet':900}}},B:{'real_flows':{'food':{'consumed':900,'unmet':0,'closing':surplus}}}}]
        return {A:{'food_shortfall':.9},B:{'food_shortfall':0.}}

    def test_request_refusal_restriction(self):
        w=self.world();rel=w['political_history']['relations'][KEY];row=w['diplomacy']['issues'][KEY]
        evidence=self.evidence(w,0);rel['tension']=.6
        with patch.object(engine,'rng',return_value=Fixed()):
            diplomacy.decide(w,engine,KEY,rel,evidence,politics.transition)
            self.assertEqual(row['pending']['kind'],'food')
            self.assertEqual(rel['state'],'peace')
            w['period']+=1;diplomacy.decide(w,engine,KEY,rel,evidence,politics.transition)
            self.assertEqual(row['rejections'],1);self.assertIsNone(row['pending'])
            w['period']+=1;diplomacy.decide(w,engine,KEY,rel,evidence,politics.transition)
            self.assertEqual(rel['state'],'dispute')
        self.assertEqual(diplomacy.factor(w,A,B),.4)
        self.assertEqual([e['kind'] for e in w['events'] if e['kind'].startswith('diplomatic_')][-4:],['diplomatic_proposal','diplomatic_refusal','diplomatic_restriction_imposed','diplomatic_transition'])
        self.assertEqual(len({e['id'] for e in w['events']}),len(w['events']))

    def test_accepted_food_contract_material_conservation(self):
        w=self.world();rel=w['political_history']['relations'][KEY];row=w['diplomacy']['issues'][KEY]
        evidence=self.evidence(w,300)
        diplomacy.decide(w,engine,KEY,rel,evidence,politics.transition)
        w['period']+=1;diplomacy.decide(w,engine,KEY,rel,evidence,politics.transition)
        self.assertIsNotNone(row['treaty']);self.assertEqual(row['treaty']['quantity'],225)
        w['period']+=1
        buyer,seller=politics.GOVERNMENTS[A],politics.GOVERNMENTS[B]
        before=(w['money'][buyer],w['money'][seller]);cash=sum(w['money'].values())
        # Reserve 100 units for the seller; capacity limits the transaction to 60.
        w['markets'][B]['price']=1.;w['markets'][B]['industries']['food']['price']=1.
        w['markets'][B]['household_spent']=100
        rows={A:{'food':dict(available=0,imports=0,exports=0)},B:{'food':dict(available=250,imports=0,exports=0)}}
        cap={KEY:60}
        deliveries=diplomacy.deliver(w,engine,rows,cap,1.)
        self.assertEqual(deliveries[0]['realized'],60)
        self.assertEqual(rows[A]['food']['available'],60);self.assertEqual(rows[B]['food']['available'],190)
        self.assertEqual(cap[KEY],0);self.assertEqual(row['treaty']['missed'],1)
        self.assertEqual((w['money'][buyer],w['money'][seller]),(before[0]-6000,before[1]+6000))
        self.assertEqual(sum(w['money'].values()),cash)
        # A reservation cannot manufacture food; no delivery below domestic demand.
        rows[B]['food']['available']=90;cap[KEY]=100
        self.assertEqual(diplomacy.deliver(w,engine,rows,cap,1.),[])
        self.assertEqual(cap[KEY],100)

    def test_generic_trade_preserves_domestic_food(self):
        w=self.world()
        for r,m in w['markets'].items():
            m.update(price=1.,spent=10000,household_spent=10000,capacity=100000)
            for k,v in m['industries'].items():v['price']=1.;v['output']=0
        w['markets'][B]['industries']['food']['output']=1
        w['season_trade_flows']=[dict(origin=B,destination=A,volume=100)]
        result=real_economy.clear(w,engine)
        self.assertEqual(result[B]['food']['exports'],0)
        self.assertEqual(result[B]['food']['consumed'],1)
        self.assertEqual(w['season_trade_flows'][0]['realized'],0)

    def test_settlement_lifts_active_restriction(self):
        w=self.world();rel=w['political_history']['relations'][KEY];row=w['diplomacy']['issues'][KEY]
        rel.update(state='dispute',since=-8,tension=.5)
        row.update(restriction=dict(initiator=A,recipient=B,until=6),rejections=1)
        evidence=self.evidence(w,0)
        with patch.object(engine,'rng',return_value=Fixed()):
            diplomacy.decide(w,engine,KEY,rel,evidence,politics.transition)
            self.assertEqual(row['pending']['kind'],'settlement')
            w['period']+=1;diplomacy.decide(w,engine,KEY,rel,evidence,politics.transition)
        self.assertEqual(rel['state'],'peace');self.assertIsNone(row['restriction']);self.assertEqual(row['rejections'],0)

class Observer(unittest.TestCase):
    def test_different_observation_same_history(self):
        base=engine.init(42,44,'full');politics.configure(base);diplomacy.configure(base)
        results=[];journals=[]
        for count,mode in [(0,'summary'),(5,'observed'),(100,'full')]:
            w=copy.deepcopy(base);observation.configure(w,count,mode);observation.refresh(w,engine)
            events=[];p=None
            with patch.object(engine,'EVENT_SINK',events.append):
                for i in range(8):
                    if i==4 and count==5:
                        observation.configure(w,25,'summary');observation.refresh(w,engine)
                    p,_=engine.step(w,p,novelty=False);engine.audit(w,p)
            for e in events:
                if e['kind']=='tracking':e.pop('observed',None)
            journals.append(events)
            self.assertLessEqual(len(w['tracked']),w['observation']['count'])
            for field in ('events','tracked','observation'):w.pop(field)
            w['config'].pop('log_mode')
            results.append(w)
        self.assertEqual(results[0],results[1]);self.assertEqual(results[1],results[2])
        self.assertEqual(journals[0],journals[1]);self.assertEqual(journals[1],journals[2])

    def test_nested_selection(self):
        w=engine.init(42,44,'full')
        observation.configure(w,5);observation.refresh(w,engine);first=list(w['tracked'])
        observation.configure(w,10);observation.refresh(w,engine)
        self.assertEqual(w['tracked'][:5],first)
