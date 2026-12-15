import copy
import unittest
from unittest.mock import patch
import engine
import opaque_dynamics as dyn
import causal_opportunities as opaque
import observation
import semantics

class Fixed:
    def __init__(self,value):self.value=value
    def random(self):return self.value

class OpaqueDynamics(unittest.TestCase):
    def world(self):
        w=engine.init(42,44,'full');dyn.configure(w);return w

    def test_coupling_and_retirement(self):
        w=self.world();r='リュセ';w['period']=0
        ids=[]
        for k in ('fuel','goods'):
            root=dict(id='CO:'+k,period=1,region=r,commodity=k,delta=500,after_bps=500,before_bps=0,event_id=1)
            w[opaque.FIELD]['records'][root['id']]=root
            ids.append(dyn.seed(w,engine,r,root))
        w['period']=1
        with patch.object(dyn,'_rng',return_value=Fixed(0)):
            out=dyn.apply(w,engine,r,{'fuel':10000,'goods':10000,'food':10000})
        self.assertEqual(out,{'fuel':10500,'goods':10500,'food':10000})
        s=w[dyn.FIELD];children=[x for x in s['lineage'].values() if x['reason']=='input_coupling']
        self.assertEqual(len(children),1);child=children[0]
        self.assertEqual(set(child['parents']),set(ids));self.assertEqual(child['depth'],1)
        self.assertEqual(len(dyn.detail(w,child['id'])['ancestors']),5)
        self.assertIsNone(s['active'][r][child['id']]['last_event'])
        w['period']=2
        with patch.object(dyn,'_rng',return_value=Fixed(.999)):
            out=dyn.apply(w,engine,r,{'fuel':10000,'goods':10000,'food':10000})
        self.assertEqual(out['goods'],10250)
        self.assertEqual(set(s['active'][r]),{child['id']})
        self.assertTrue(all(x in s['lineage'] for x in ids))

    def test_scarcity_response_uses_previous_realized_effect(self):
        w=self.world();r='リュセ';root=dict(id='CO:food',period=1,region=r,commodity='food',
            delta=-600,after_bps=-600,before_bps=0,event_id=1)
        w[opaque.FIELD]['records'][root['id']]=root;parent=dyn.seed(w,engine,r,root)
        w['period']=1;w['market_history']=[{r:{'real_flows':{'food':{'unmet':50,'consumed':50}}}}]
        with patch.object(dyn,'_rng',return_value=Fixed(0)):
            dyn.apply(w,engine,r,{'food':10000,'fuel':10000,'goods':10000})
        child=next(x for x in w[dyn.FIELD]['lineage'].values() if x['reason']=='scarcity_response')
        self.assertEqual(child['parents'],[parent]);self.assertEqual(child['evidence']['prior_shortage'],.5)
        self.assertEqual(child['initial_bps'],300)

    def test_observation_and_annotations_independent(self):
        base=self.world();states=[];journals=[]
        for count,mode,interpret in [(0,'summary',False),(100,'full',True)]:
            w=copy.deepcopy(base);observation.configure(w,count,mode);observation.refresh(w,engine)
            events=[];p=None
            with patch.object(engine,'EVENT_SINK',events.append):
                for _ in range(12):
                    p,_=engine.step(w,p,novelty=False);engine.audit(w,p)
                    if interpret:
                        for id,r in w[dyn.FIELD]['lineage'].items():
                            if id not in w.get('opaque_interpretations',{}):
                                semantics.assign(w,'opaque_phenomenon',id,'name','仮説',[f"event:{r['event_id']}"])
                dyn.audit(w,full=True)
            self.assertTrue(any(e['kind']=='opaque_phenomenon_effect' for e in events))
            self.assertTrue(any(e['kind']=='opaque_phenomenon_ended' for e in events))
            for e in events:
                if e['kind']=='tracking':e.pop('observed',None)
            journals.append(events)
            for k in ('events','tracked','observation','opaque_interpretations'):w.pop(k,None)
            w['config'].pop('log_mode');states.append(w)
        self.assertEqual(states[0],states[1]);self.assertEqual(journals[0],journals[1])

    def test_no_retroactive_seeding(self):
        w=engine.init(42,44,'full');opaque.configure(w)
        p=None
        for _ in range(4):p,_=engine.step(w,p,novelty=False)
        self.assertTrue(w[opaque.FIELD]['records']);old=set(w[opaque.FIELD]['records'])
        dyn.configure(w)
        self.assertFalse(w[dyn.FIELD]['lineage'])
        for _ in range(4):p,_=engine.step(w,p,novelty=False)
        dyn.audit(w,full=True)
        self.assertTrue(w[dyn.FIELD]['lineage'])
        self.assertFalse(any(x['reason']=='root' and x['parents'][0] in old for x in w[dyn.FIELD]['lineage'].values()))

if __name__=='__main__':unittest.main()
