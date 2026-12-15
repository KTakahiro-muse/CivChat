import copy
import json
import random
import unittest
from collections import Counter
from fractions import Fraction as F
from itertools import product
from math import comb

import demographic_cohorts as dem
import cohort_migration as mig
import conditional_history as history
import engine
import sf_mode
import observation
import world_laws


def token(identity):return tuple(identity[k] for k in ('region','origin_period','origin_age','origin_rank'))


def tiny():
    return dict(seed=42,period=0,phase='ready',pop_tracked=1,
        regions={r:dict(population=n,birth_rate_per_thousand=32,death_rate_per_thousand=24,skilled_annual_wage=100,cost_index=100) for r,n in [('A',100),('B',110),('C',105)]},
        sites={r:r for r in 'ABC'},routes=[dict(a=a,b=b,days=1,fare=0) for a,b in [('A','B'),('B','C'),('A','C')]])


def advance(w,n=1):
    for _ in range(n):
        w['period']+=3;dem.advance(w);w['period']+=1;dem.audit(w,True)


@unittest.skipUnless(hasattr(random.Random(),'binomialvariate'),'demographic cohorts require Python 3.12+')
class CohortMigrationTests(unittest.TestCase):
    def test_multinomial_kernel(self):
        probs=[F(1,10),F(1,5),F(7,10)]
        micro=Counter()
        for labels in product(range(3),repeat=4):
            k=(labels.count(0),labels.count(1));mass=F(1)
            for label in labels:mass*=probs[label]
            micro[k]+=mass
        def binom(n,k,p):return comb(n,k)*p**k*(1-p)**(n-k)
        grouped={(k,j):binom(4,k,probs[0])*binom(4-k,j,probs[1]/(1-probs[0])) for k in range(5) for j in range(5-k)}
        self.assertEqual(dict(micro),grouped);self.assertEqual(sum(grouped.values()),1)

    def test_exhaustive_partition(self):
        w=tiny();dem.configure(w);mig.configure(w,1000)
        before=None;seen_moves=0
        for y in range(5):
            if y:advance(w)
            p=w['period'];view=dem.CohortHistoryView(w,p);cohorts=view.history[0][-1]
            tasks=[(r,a,k) for r,ages in cohorts.items() for a,n in enumerate(ages) for k in range(n)]
            after={}
            for r,a,k in tasks:
                j=view.journey(r,a,k);identity=token(j['identity'])
                self.assertNotIn(identity,after)
                self.assertEqual(a,j['identity']['origin_age']+(p-j['identity']['origin_period'])//4)
                self.assertEqual(j['moves'],sorted(j['moves'],key=lambda x:x['period']))
                after[identity]=(r,a,k)
            if before is not None:
                deaths=set();individual_moves=set()
                for r,x in w[dem.FIELD]['regions'].items():
                    for a,n in enumerate(x['flows'][-1]['deaths']):
                        for k in range(n):
                            id=token(dem.death_at(w,r,p,a,k)['identity'])
                            self.assertNotIn(id,deaths);deaths.add(id)
                for edge in mig.row_at(w,p)['edges']:
                    for a,n in enumerate(edge['ages']):
                        for rank in range(n):
                            data=dem.migrant_at(w,p,edge['origin'],edge['destination'],a,rank)
                            identity=token(data['identity'])
                            self.assertNotIn(identity,individual_moves);individual_moves.add(identity)
                            self.assertEqual(after[identity],(edge['destination'],a,data['end']['rank']))
                            self.assertEqual(before[identity][0],edge['origin'])
                old=set(before);newborns={id for id in after if id not in old}
                self.assertFalse(deaths & set(after))
                self.assertEqual(old,deaths|(set(after)-newborns))
                self.assertTrue(all(id[1]==p and id[2]==0 for id in newborns))
                self.assertEqual(individual_moves,{id for id in after if id in before and before[id][0]!=after[id][0]})
                seen_moves+=len(individual_moves)
            before=after
        self.assertGreater(seen_moves,0)
        # Every initial identity can also be followed forward to its final
        # rank or exact death rank; the backward query must agree.
        for r,ages in view.history[0][0].items():
            for a,n in enumerate(ages):
                for k in range(n):
                    f=dem.follow_at(w,r,0,a,k,w['period']);end=f['end']
                    if f['alive']:
                        q=view.journey(end['region'],end['age'],end['rank'])
                        self.assertEqual(f['moves'],q['moves'])
                        self.assertEqual(f['identity'],q['identity'])
                    else:
                        q=dem.death_at(w,end['region'],end['period'],end['opening_age'],end['death_rank'])
                        self.assertEqual(f['identity'],q['identity'])
        frozen=json.dumps(w,sort_keys=True)
        for r,a,k in reversed(tasks):
            self.assertEqual(token(view.journey(r,a,k)['identity']),next(id for id,t in after.items() if t==(r,a,k)))
        self.assertEqual(frozen,json.dumps(w,sort_keys=True))

    def test_closed_corridor_pathwise_counts(self):
        a=tiny();b=copy.deepcopy(a);dem.configure(a);dem.configure(b)
        mig.configure(a,1000);mig.configure(b,1000,[dict(regions=['B','A'],start_year=1,end_year=1)])
        advance(a);advance(b)
        x=mig.row_at(a,4);y=mig.row_at(b,4)
        blocked=lambda e:{e['origin'],e['destination']}=={'A','B'}
        self.assertEqual([e for e in x['edges'] if not blocked(e)],y['edges'])
        self.assertEqual([e for e in x['edges'] if blocked(e)],y['blocked'])
        self.assertEqual(sum(a['regions'][r]['population'] for r in 'ABC'),sum(b['regions'][r]['population'] for r in 'ABC'))
        advance(b);self.assertFalse(mig.row_at(b,8)['blocked'])

    def test_closure_keeps_other_identities_and_record_is_audited(self):
        a=tiny();b=copy.deepcopy(a);dem.configure(a);dem.configure(b)
        mig.configure(a,1000);mig.configure(b,1000,[dict(regions=['B','A'],start_year=1,end_year=1)])
        advance(a);advance(b);pre=dem.trace_all(a,4)[1][-1];x,y=mig.row_at(a,4),mig.row_at(b,4)
        for r,ages in pre.items():
            for age,n in enumerate(ages):
                for k in range(n):
                    p=mig.forward_rank(a,pre,x,r,age,k);q=mig.forward_rank(b,pre,y,r,age,k)
                    if p[0]!=q[0]:self.assertEqual({r,p[0]},{'A','B'});self.assertEqual(q[0],r)
        b['demographic_cohorts']['migration']['flows'][0]['blocked']=[]
        with self.assertRaises(ValueError):dem.audit(b,True)

    def test_size_proxy(self):
        a=engine.init(42,100,'summary');b=copy.deepcopy(a)
        dem.configure(a);dem.configure(b);mig.configure(a);mig.configure(b,sizing='initial-destination-size')
        advance(a);advance(b)
        self.assertLess(b['regions']['リュセ']['population'],a['regions']['リュセ']['population'])
        self.assertEqual(sum(x['population'] for x in a['regions'].values()),sum(x['population'] for x in b['regions'].values()))
        advance(b,5);dem.audit(b,True)

    def test_zero_rate_and_late_activation(self):
        a=tiny();dem.configure(a);advance(a,2);b=copy.deepcopy(a)
        mig.configure(b,0);advance(a,3);advance(b,3)
        for r in 'ABC':
            self.assertEqual(dem.trace(a,r,20),dem.trace(b,r,20))
            for age,n in enumerate(dem.trace(a,r,20)[-1]):
                if n:self.assertEqual(dem.person_at(a,r,20,age,0),dem.person_at(b,r,20,age,0))

    def test_resume_order_and_validation(self):
        a=tiny();b=copy.deepcopy(a);b['routes'].reverse()
        for w in (a,b):dem.configure(w);mig.configure(w,1000);advance(w,2)
        self.assertEqual(a[dem.FIELD],b[dem.FIELD]);b=json.loads(json.dumps(a))
        advance(a,3);advance(b,3);self.assertEqual(a,b)
        bad=copy.deepcopy(a);bad[dem.FIELD]['migration']['flows'][-1]['edges'][0]['ages'][18]+=10000
        with self.assertRaises(ValueError):dem.audit(bad,True)
        with self.assertRaises(ValueError):dem.audit(bad)
        for invalid in (dict(regions=['A','D'],start_year=1,end_year=2),dict(regions=['A','B'],start_year=0,end_year=1)):
            c=tiny();dem.configure(c)
            with self.assertRaises(ValueError):mig.configure(c,100,[invalid])

    def test_actual_engine_and_fixed_law(self):
        runs=[]
        for n,obs in [(100,25),(200,0),(400,100)]:
            w=engine.init(42,n,'summary');world_laws.configure(w,'fixed:60');sf_mode.configure(w)
            observation.configure(w,obs);observation.refresh(w,engine)
            dem.configure(w);mig.configure(w,100);history.configure(w)
            p=None
            for _ in range(8):p,ok=engine.step(w,p,novelty=False);self.assertTrue(ok)
            engine.audit(w,p);dem.audit(w,True);history.audit(w,True)
            self.assertTrue(all(sum(x['ages'][60:])==0 for x in w[dem.FIELD]['regions'].values()))
            self.assertGreater(w['event_counts'].get('demographic_migration_flow',0),0)
            runs.append(w[dem.FIELD])
        self.assertEqual(runs[0],runs[1]);self.assertEqual(runs[0],runs[2])


if __name__=='__main__':unittest.main()
