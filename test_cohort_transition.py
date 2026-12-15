import copy
import json
import unittest
from itertools import product
import cohort_transition as c


class Cohort(unittest.TestCase):
    def test_exact_macro_micro_equivalence_and_total_failure(self):
        sizes=[3,3]
        grouped={}
        totals={}
        witness=False
        for state in product((0,1),repeat=6):
            counts=(sum(state[:3]),sum(state[3:]))
            micro=c.micro_distribution(state,sizes,3)
            self.assertEqual(micro,c.macro_distribution(sizes,counts,3))
            self.assertEqual(sum(micro.values()),1)
            self.assertEqual(grouped.setdefault(counts,micro),micro)
            marginal={}
            for k,p in micro.items():marginal[sum(k)]=marginal.get(sum(k),0)+p
            if sum(counts) in totals and totals[sum(counts)]!=marginal:witness=True
            totals[sum(counts)]=marginal
        self.assertTrue(witness)

    def test_homogeneous_total_is_sufficient(self):
        totals={}
        for counts in product(range(4),repeat=2):
            marginal={}
            for k,p in c.macro_distribution([3,3],counts,1).items():marginal[sum(k)]=marginal.get(sum(k),0)+p
            self.assertEqual(totals.setdefault(sum(counts),marginal),marginal)

    def test_optional_numpy_allocation(self):
        try:import numpy
        except ImportError:self.skipTest('numpy not installed')
        s=c.new([21,18],[6,7],42,allocation=c.NP_ALLOC);py=c.new([21,18],[6,7],42)
        for _ in range(12):c.step(s);c.step(py)
        self.assertEqual(s['rows'],py['rows'])  # allocation does not change counts
        for g,groups in enumerate(c.replay(s)):
            self.assertEqual(set(groups[0]+groups[1]),set(range(s['sizes'][g])))
            for state,ids in enumerate(groups):
                self.assertEqual([c.identity(s,12,g,state,i) for i in reversed(range(len(ids)))],[(g,id) for id in reversed(ids)])
        bad=copy.deepcopy(s);bad['allocation_version']='invalid'
        with self.assertRaises(ValueError):c.identity(bad,12,0,1,0)

    def test_longitudinal_identity_reconstruction(self):
        s=c.new([12,9],[4,6],42)
        for _ in range(20):c.step(s)
        c.audit(s);before=copy.deepcopy(s)
        fine=c.replay(s)
        for g,groups in enumerate(fine):
            self.assertEqual(set(groups[0]+groups[1]),set(range(s['sizes'][g])))
            for state,ids in enumerate(groups):
                self.assertEqual([c.identity(s,20,g,state,i) for i in reversed(range(len(ids)))],[(g,id) for id in reversed(ids)])
        self.assertEqual(s,before)
        restored=json.loads(json.dumps(s));c.step(restored);c.step(s);self.assertEqual(restored,s)

if __name__=='__main__':unittest.main()
