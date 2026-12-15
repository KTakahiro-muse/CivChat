import copy
import json
from fractions import Fraction
import unittest
from historical_refinement import ClosedBlock, Contradiction, LimitExceeded


def equal(a,b):
    return dict(kind='table',vars=[a,b],rows=[dict(values=[v,v],weight=1) for v in ('X','Y')])

def example():
    return dict(variables={'a':['X','Y'],'b':['X','Y'],'c':['Y','X']},factors=[
        equal('a','b'),equal('b','c'),
        dict(kind='table',vars=['a'],rows=[dict(values=['X'],weight=3),dict(values=['Y'],weight=1)])])


class ClosedBlockTests(unittest.TestCase):
    def test_joint_projection_and_exact_distribution(self):
        b=ClosedBlock(example(),seed=42)
        expected=b.sample()['values'];self.assertEqual(len(set(expected.values())),1)
        for names in [('a','c','b'),('c','a','b'),('b','c','a')]:
            self.assertEqual({k:b.sample([k])['values'][k] for k in names},expected)
        self.assertEqual(b.marginals(['c'])['marginals']['c'],dict(weights={'X':3,'Y':1},total=4))
        self.assertEqual(b.probability({'a':'Y','c':'Y'}),Fraction(1,4))
        self.assertEqual(b.probability({'a':'X','b':'Y'}),0)
        restored=ClosedBlock.restore(json.loads(json.dumps(b.export())))
        self.assertEqual(restored.sample(),b.sample())
        with self.assertRaises(Contradiction):b.sample(['a'],evidence={'b':'Y','c':'X'})
        self.assertEqual(b.sample(['c'],evidence={'a':'Y'})['values'],{'c':'Y'})
        self.assertEqual(b.sample()['values'],expected)
        invalid=b.export();invalid['seed']=43
        with self.assertRaises(ValueError):ClosedBlock.restore(invalid)

    def test_order_and_independent_components(self):
        a=example();b=ClosedBlock(a,seed=42);s=b.sample()['values']
        a['factors'].reverse();a['variables']=dict(reversed(list(a['variables'].items())))
        for f in a['factors']:
            f['vars'].reverse()
            for r in f['rows']:r['values'].reverse()
            f['rows'].reverse()
        self.assertEqual(ClosedBlock(a,seed=42).sample(),b.sample())
        a['variables']['independent']=['red','blue']
        self.assertEqual(ClosedBlock(a,seed=42).sample(['a','b','c'])['values'],s)

    def test_exact_linear_conservation(self):
        spec=dict(variables={'x':['a','b'],'y':['a','b']},factors=[
            dict(kind='linear',terms={'x':{'a':7,'b':0},'y':{'a':7,'b':0}},target=7)])
        b=ClosedBlock(spec,seed=123);self.assertEqual(b.accepted_states,2)
        self.assertEqual(b.probability({'x':'a'}),Fraction(1,2))
        self.assertNotEqual(*b.sample()['values'].values())
        spec['factors'][0]['target']=8
        with self.assertRaises(Contradiction):ClosedBlock(spec)

    def test_tree_exact_marginals_and_large_closed_tree(self):
        spec=example()
        spec['variables']['d']=['X','Y']
        spec['factors'].append(dict(kind='table',vars=['b','d'],rows=[
            dict(values=[x,y],weight=w) for x,y,w in [('X','X',1),('X','Y',4),('Y','X',2),('Y','Y',1)]]))
        a=ClosedBlock(spec,seed=42);b=ClosedBlock(spec,seed=42,strategy='tree')
        self.assertEqual(a.accepted_states,b.accepted_states)
        self.assertEqual(a.marginals(),b.marginals())
        self.assertEqual(a.marginals(evidence={'d':'X'}),b.marginals(evidence={'d':'X'}))
        self.assertEqual(a.probability({'d':'X','c':'Y'}),b.probability({'d':'X','c':'Y'}))
        self.assertEqual(b.sample()['values'],{k:b.sample([k])['values'][k] for k in ('d','c','b','a')})
        self.assertEqual(b.sample(),ClosedBlock.restore(json.loads(json.dumps(b.export()))).sample())
        with self.assertRaises(Contradiction):b.marginals(evidence={'a':'X','c':'Y'})
        large=dict(variables={str(i):['X','Y'] for i in range(100)},factors=[equal(str(i),str(i+1)) for i in range(99)])
        tree=ClosedBlock(large,strategy='tree');self.assertEqual(tree.accepted_states,2)
        self.assertEqual(len(set(tree.sample()['values'].values())),1)
        self.assertEqual(tree.logical_states,2**100)
        large['factors'].append(equal('99','0'))
        with self.assertRaises(ValueError):ClosedBlock(large,strategy='tree')

    def test_fixed_lifetime_constraint_and_ontology_revision(self):
        spec=dict(variables={'ageA':['30','59'],'ageB':['30','59'],'deathA':['no','yes'],'deathB':['no','yes']},factors=[
            dict(kind='table',vars=['age'+x,'death'+x],rows=[dict(values=['30','no'],weight=1),dict(values=['59','yes'],weight=1)]) for x in ('A','B')])
        spec['factors'].append(dict(kind='linear',terms={'death'+x:{'no':0,'yes':1} for x in ('A','B')},target=1))
        b=ClosedBlock(spec);self.assertEqual(b.accepted_states,2)
        self.assertEqual(b.sample(['deathA','deathB'],evidence={'ageA':'59'})['values'],{'deathA':'yes','deathB':'no'})
        with self.assertRaises(Contradiction):b.sample(evidence={'ageA':'30','ageB':'30'})
        with self.assertRaises(ValueError):b.sample(evidence={'ageA':'unknown'})
        revised=copy.deepcopy(spec);revised['variables']['ageA'].append('unknown')
        self.assertNotEqual(ClosedBlock(revised).digest,b.digest)

    def test_budget_and_component_decomposition(self):
        spec=dict(variables={str(i):['X','Y'] for i in range(24)},factors=[])
        b=ClosedBlock(spec,max_states=48)
        self.assertEqual(b.proposed_states,48)
        spec['factors']=[equal(str(i),str(i+1)) for i in range(23)]
        with self.assertRaises(LimitExceeded):ClosedBlock(spec)
        with self.assertRaises(ValueError):ClosedBlock(example(),max_states=0)

if __name__=='__main__':unittest.main()
