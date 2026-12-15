import copy
import unittest
from unittest.mock import patch

import causal_rules
import early_mining
import engine as e
import evolution
import future_resources
import innovation_runtime
import mining_lab
import research_graph
import sf_mode

class SFModeTest(unittest.TestCase):
    def test_default_and_explicit_on(self):
        self.assertTrue(sf_mode.enabled({}))
        w=e.init(42,44,'full')
        v=copy.deepcopy(w)
        sf_mode.configure(v,True)
        p,done=e.step(w,None,novelty=False)
        q,done_on=e.step(v,None,novelty=False)
        self.assertEqual(done,done_on)
        del v['sf_enabled']
        self.assertEqual(w,v)

    def test_legacy_off(self):
        w=e.init(42,44,'full')
        sf_mode.configure(w,False)
        p=None
        for _ in range(4):
            p,done=e.step(w,p,novelty=False)
            self.assertTrue(done)
        self.assertIsNone(p)
        self.assertEqual(w['physics_meta'],dict(trials=0,originals=0))
        self.assertEqual(w['maintenance_year'],-1)
        self.assertTrue(any(x['kind']=='activity' and x.get('activity')=='research' for x in w['events']))
        self.assertTrue(any(x['kind']=='payment' for x in w['events']))
        e.audit(w,p)

    def test_modern_off(self):
        w=e.init(42,44,'full')
        w.update(mining_program_version=2,early_mining_version=1,reform_version=2,
                 social_dynamics_version=1,evolution_version=1)
        sf_mode.configure(w,False)
        self.assertTrue(mining_lab.active(w)) # also enables non-SF institutions
        with patch.object(mining_lab,'run',side_effect=AssertionError('SF mining called')), \
             patch.object(e.inst,'run',wraps=e.inst.run) as institutions:
            p,done=e.step(w,None,novelty=False)
        self.assertTrue(done)
        self.assertIsNone(p)
        institutions.assert_called_once()
        self.assertNotIn('mining_lab',w)
        self.assertNotIn('future_resource_history',w)
        self.assertEqual(w['physics_meta']['trials'],0)
        self.assertFalse(evolution.pool_request(w,e,'09',1,e.rng(w,'test'))['view']['mining_authorized'])
        e.audit(w,p)

    def test_sf_direct_entrypoints_and_causal_cost(self):
        w=e.init(42,44,'full')
        sf_mode.configure(w,False)
        e.begin(w)
        marker=object()
        self.assertIs(early_mining.run(w,marker,e,None),marker)
        self.assertIs(future_resources.run(w,marker,e),marker)
        self.assertIs(mining_lab.run(w,marker,pay=None,log=None,rng=None,live=None,make=None,study=None),marker)
        with self.assertRaisesRegex(ValueError,'future mining disabled'):
            mining_lab.validate_protocol(w,'09',dict(op='lab_protocol',family='thermal',lead=24,chars=1,repeats=1))
        self.assertFalse(research_graph.register_node(w,e,'09',{},'test'))
        self.assertEqual(research_graph.advocate(w,e,'09','reach',1),0.)
        rec={'id':'test','actor':'09','period':0,'name':'test'}
        state={}
        before=(e.amount(w,'09'),w['actors']['09']['hours'])
        innovation_runtime.run(w,None,rec,state,e,'09',{'mode':'lab'})
        self.assertEqual(state,{})
        spec={'schema':2,'state':{'n':{'initial':0,'min':0,'max':1,'scope':'rule'}},
              'rules':[{'id':'x','selector':'origin','effects':[{'op':'research_priority','axis':'reach','value':1}],'outcome':{'effect':0,'minimum':1},'cents':50,'hours':2},
                       {'id':'y','selector':'origin','effects':[{'op':'add_state','field':'n','value':1}],'outcome':{'effect':0,'minimum':1}}]}
        causal_rules.run(w,None,rec,state,e,spec)
        self.assertEqual((e.amount(w,'09'),w['actors']['09']['hours']),before)
        self.assertNotIn('x',state['outcomes'])
        self.assertEqual(state['outcomes']['y']['achieved'],1)

if __name__=='__main__':
    unittest.main()
