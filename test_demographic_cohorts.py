import copy
import json
import os
import random
import unittest
from unittest.mock import patch

import demographic_cohorts as dem
import conditional_history as history
import engine
import world_laws

SUPPORTED=hasattr(random.Random(),'binomialvariate')


@unittest.skipUnless(SUPPORTED,'demographic cohorts require Python 3.12+')
class DemographicCohortTests(unittest.TestCase):
    def tiny(self,n=1000):
        return dict(seed=42,period=0,phase='ready',pop_tracked=1,regions={'R':dict(population=n,
                    birth_rate_per_thousand=32,death_rate_per_thousand=24)})

    def advance(self,w,years):
        for _ in range(years):
            w['period']+=3;dem.advance(w);w['period']+=1
            dem.audit(w,full=True)

    def test_runtime_label_is_patch_insensitive(self):
        # Regression (PR #97 flag-baseline CI failure, 2026-12-18): the
        # stored runtime label used the full patch version, so world
        # digests differed between patch releases (golden under 3.12.3,
        # CI on the latest 3.12 patch) even with identical ledgers.
        import platform
        major,minor=platform.python_version_tuple()[:2]
        self.assertEqual(dem.runtime_label(),f'{major}.{minor}')
        self.assertTrue(dem._runtime_matches(f'{major}.{minor}.999'))
        self.assertTrue(dem._runtime_matches(dem.runtime_label()))
        self.assertFalse(dem._runtime_matches(f'{major}.{int(minor)+1}.0'))
        w=self.tiny();dem.configure(w)
        self.assertEqual(w[dem.FIELD]['python'],dem.runtime_label())
        # A world stamped by an older build of the same minor series
        # (full patch string) still audits and advances.
        w[dem.FIELD]['python']=f'{major}.{minor}.3'
        dem.audit(w);self.advance(w,1)

    def test_baseline_and_calibration(self):
        w=self.tiny(4200000);dem.configure(w);row=w[dem.FIELD]['regions']['R'];ages=row['ages']
        self.assertEqual(sum(ages),4200000)
        p=[1. if a==dem.MAX_AGE else min(1.,dem.ordinary_hazard(a)*row['death_scale']) for a in range(len(ages))]
        self.assertAlmostEqual(sum(n*q for n,q in zip(ages,p))/sum(ages)*1000,24.)
        self.assertAlmostEqual(sum(ages[a]*(1-p[a]) for a in range(17,46))*row['fertility']/sum(ages)*1000,32.)

    def test_order_resume_and_audit(self):
        w=self.tiny();dem.configure(w);self.advance(w,6)
        before=json.dumps(w,sort_keys=True)
        tasks=[(p,a,k) for p in [0,4,12,24] for a,n in enumerate(dem.summary(w,'R',p)['ages']) for k in range(min(2,n))]
        forward=[dem.person_at(w,'R',*q) for q in tasks]
        self.assertEqual(forward,list(reversed([dem.person_at(w,'R',*q) for q in reversed(tasks)])))
        self.assertEqual(before,json.dumps(w,sort_keys=True))
        b=json.loads(before);self.advance(w,5);self.advance(b,5);self.assertEqual(w,b)
        x=copy.deepcopy(w);x[dem.FIELD]['regions']['R']['flows'][0]['deaths'][0]+=1
        with self.assertRaises(ValueError):dem.audit(x,full=True)

    def test_unique_survivor_identity_and_age(self):
        w=self.tiny(150);dem.configure(w);self.advance(w,4)
        for i in range(5):
            p=i*4;ages=dem.summary(w,'R',p)['ages'];identities=[]
            for a,n in enumerate(ages):
                for k in range(n):
                    ident=dem.person_at(w,'R',p,a,k)
                    self.assertEqual(a,ident['origin_age']+(p-ident['origin_period'])//4)
                    identities.append(json.dumps(ident,sort_keys=True))
            self.assertEqual(len(set(identities)),sum(ages))
            if i:
                old=dem.summary(w,'R',p-4)['ages'];ds=dem.summary(w,'R',p)['flow']['deaths']
                for a,n in enumerate(old):
                    known={json.dumps(dem.person_at(w,'R',p-4,a,k),sort_keys=True) for k in range(n)}
                    died={json.dumps(dem.death_at(w,'R',p,a,k)['identity'],sort_keys=True) for k in range(ds[a])}
                    kept={json.dumps(dem.person_at(w,'R',p,a+1,k),sort_keys=True) for k in range(n-ds[a])}
                    self.assertFalse(died & kept);self.assertEqual(died|kept,known)

    def test_fixed_law_from_same_age_profile(self):
        a=self.tiny(10000);b=copy.deepcopy(a);world_laws.configure(b,'fixed:60')
        dem.configure(a);dem.configure(b)
        self.assertEqual(a[dem.FIELD]['regions']['R']['initial'],b[dem.FIELD]['regions']['R']['initial'])
        self.advance(a,1);self.advance(b,1)
        x=b[dem.FIELD]['regions']['R'];self.assertEqual(sum(x['ages'][60:]),0)
        self.assertEqual(sum(x['flows'][0]['deaths']),sum(x['initial'][59:]))
        self.advance(b,100);self.assertEqual(sum(x['ages'][60:]),0)
        dem.audit(b,full=True)

    def test_optional_numpy_backend(self):
        try:import numpy as np
        except ImportError:self.skipTest('numpy not installed')
        a=self.tiny(10000);b=copy.deepcopy(a)
        dem.configure(a);dem.configure(b,dem.NUMPY_ALLOCATION)
        self.advance(a,6);self.advance(b,6)
        self.assertEqual(a[dem.FIELD]['regions'],b[dem.FIELD]['regions'])
        self.assertEqual(b[dem.FIELD]['allocation_version'],np.__version__)
        x=dem.person_at(b,'R',24,25,0)
        self.assertEqual(x,dem.person_at(json.loads(json.dumps(b)),'R',24,25,0))
        b[dem.FIELD]['allocation_version']='different'
        with self.assertRaises(ValueError):dem.audit(b)

    def test_gates_and_counterfactual_effects(self):
        w=self.tiny();dem.configure(w)
        with self.assertRaises(ValueError):dem.configure(w)
        with self.assertRaises(ValueError):dem.advance(w)
        with self.assertRaises(ValueError):dem.person_at(w,'R',0,0,-1)
        self.advance(w,1)
        with self.assertRaises(ValueError):dem.advance(w)

    def test_engine_count_and_conditional_history(self):
        results=[]
        for n in (44,100,200):
            w=engine.init(42,n,'summary');dem.configure(w);history.configure(w)
            for _ in range(4):
                p,ok=engine.step(w,None,novelty=False);self.assertTrue(ok)
            dem.audit(w,full=True);history.audit(w,full=True)
            for r,row in w[dem.FIELD]['regions'].items():
                flow=history._flow(w,r,4)
                self.assertEqual(flow['deaths'],sum(row['flows'][-1]['deaths']))
                self.assertEqual(flow['births'],row['flows'][-1]['births'])
                self.assertEqual(flow['model'],'demographic_cohorts')
                self.assertEqual(history.query(w,r,4,'opportunity')['size'],sum(row['initial']))
                with self.assertRaises(ValueError):history.query(w,r,4,'person',0)
                with self.assertRaises(ValueError):history.query(w,r,4,'death')
            results.append(w[dem.FIELD])
        self.assertEqual(results[0],results[1]);self.assertEqual(results[0],results[2])


if __name__=='__main__':unittest.main()
