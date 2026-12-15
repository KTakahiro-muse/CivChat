import copy,unittest
from test_cumulative_emergence import Local,fixture
import causal_rules as cr
import functional_culture as fc
import engine,emergence

class API(Local):
    make=staticmethod(engine.make)

def spec(kind,topic,inputs=()):
    rule=dict(id='r',selector='origin',effects=[dict(op='produce',kind=kind,topic=topic,units=1,price=1)],outcome=dict(effect=0,minimum=1))
    if inputs:rule['artifact_inputs']=list(inputs)
    return dict(schema=2,rules=[rule])

def world():
    w=fixture()
    w.update(actors={k:dict(location='x',hours=500,known_objects=[],inventory={}) for k in ('a','b')},
             money={'a':10000,'b':10000,API.BG:0},objects={},neighbors={},ties={},innovations=[],event_seq=0,events=[],event_counts={},annual_counts={},config={'log_mode':'full'})
    fc.configure(w)
    return w

def execute(w,k,rid,s):
    cr.validate(s)
    state={}
    cr.run(w,None,dict(id=rid,actor=k,period=w['period']-1),state,API,s)
    return state

class FunctionalCulture(unittest.TestCase):
    def test_real_chain_and_transmission(self):
        w=world()
        requires=[{'source':'1:a','kind':'teaching_material'}]
        second=spec('equipment','tool',requires)
        self.assertEqual(execute(w,'b','2:b',second).get('attempts',0),0)
        self.assertEqual(w['money']['b'],10000)
        self.assertEqual(execute(w,'a','1:a',spec('teaching_material','manual'))['successes'],1)
        oid=next(iter(w['objects']))
        self.assertEqual(w['objects'][oid]['innovation_artifact'],dict(source='1:a',inputs=[]))
        w['actors']['b']['known_objects'].append(oid)
        frozen={'view':{'functional_artifacts':fc.view(w,'b')}}
        fc.validate_origin(w,frozen,requires)
        self.assertFalse(frozen['view']['functional_artifacts'][0]['usable'])
        self.assertEqual(execute(w,'b','2:b',second).get('attempts',0),0)
        # Exact ownership semantics of engine.sell: seller stock decreases,
        # buyer inventory increases, same object identifier.
        w['objects'][oid]['units']=0;w['actors']['b']['inventory'][oid]=1
        self.assertEqual(execute(w,'b','2:b',second)['successes'],1)
        tool=list(w['objects'])[-1]
        third=spec('publication','tool usage notes',[{'source':'2:b','kind':'equipment'}])
        self.assertEqual(execute(w,'b','3:b',third)['successes'],1)
        self.assertEqual(w['objects'][tool]['innovation_artifact']['inputs'],[oid])
        self.assertEqual(w['objects'][list(w['objects'])[-1]]['innovation_artifact']['inputs'],[tool])
        self.assertEqual([x[1]['inputs'] for x in w['log'] if x[0]=='innovation_artifact_used'],[[oid],[tool]])
        self.assertEqual(w['actors']['b']['inventory'][oid],1)

    def test_origin_validation_and_portability(self):
        w=world();s=spec('equipment','tool',[{'source':'1:a','kind':'teaching_material'}])
        with self.assertRaises(ValueError):fc.validate_origin(w,{'view':{}},fc.requirements(s))
        s['rules'][0]['artifact_inputs']*=2
        with self.assertRaises(ValueError):cr.validate(s)
        s['rules'][0]['artifact_inputs'].pop()
        s['rules'][0]['conditions']=[dict(field='cash',op='>',value=0)]
        with self.assertRaisesRegex(ValueError,'historical artifacts'):
            emergence.validate_mechanism(dict(id='sample',source=dict(innovation='2:b',sha256='a'*64,attempts=1,successes=1),spec=s))

    def test_disabled_and_failed_creation(self):
        w=world();del w['functional_culture_version']
        execute(w,'a','1:a',spec('teaching_material','manual'))
        self.assertNotIn('innovation_artifact',next(iter(w['objects'].values())))
        fc.configure(w);w['actors']['a']['hours']=0
        self.assertEqual(execute(w,'a','2:a',spec('equipment','tool'))['failures'],1)
        self.assertEqual(len(w['objects']),1)

    def test_both_dependency_flags(self):
        w=world();w['artifact_dependency_version']=1
        execute(w,'a','1:a',spec('teaching_material','manual'))
        oid=next(iter(w['objects']))
        self.assertEqual(w['objects'][oid]['produced_by'],'1:a')
        self.assertEqual(w['objects'][oid]['innovation_artifact']['source'],'1:a')
        w['innovations']=[dict(id='1:a',status='implemented')]
        child=spec('equipment','tool',[{'source':'1:a','kind':'teaching_material'}])
        child['requires']=['1:a']
        child['rules'][0]['conditions']=[dict(field='artifact:1:a',op='>=',value=1)]
        w['actors']['b']['known_objects'].append(oid)
        self.assertEqual(execute(w,'b','2:b',child).get('attempts',0),0)
        w['actors']['b']['inventory'][oid]=1
        self.assertEqual(execute(w,'b','2:b',child)['successes'],1)
        obj=w['objects'][list(w['objects'])[-1]]
        self.assertEqual(obj['produced_by'],'2:b')
        self.assertEqual(obj['innovation_artifact']['inputs'],[oid])
        outcome=[e for kind,e in w['log'] if kind=='causal_outcome'][-1]
        self.assertEqual(outcome['dependency_artifacts'],{'1:a':[oid]})

    def test_dependency_index_replay(self):
        w=world();w['innovations']=[dict(id='1:a',status='implemented',state={'values':{'score':1}})]
        s=spec('equipment','tool');s['requires']=['1:a']
        s['rules'][0]['conditions']=[dict(field='dependency:1:a:score',op='>=',value=1)]
        cr.validate(s)
        w2=copy.deepcopy(w);r=dict(id='2:a',actor='a',period=0);a={};b={}
        cr.run(w,None,r,a,API,s)
        cr.run(w2,None,r,b,API,s,cr.ContactIndex(w2,API))
        self.assertEqual((w,a),(w2,b))

if __name__=='__main__':unittest.main()
