import copy
import json
import random
import unittest
from unittest.mock import patch
import engine
import conditional_history as history
from deferred_probability import Allocation, hypergeometric, sparse_binomial


class AllocationTests(unittest.TestCase):
    def test_consistent_partition_and_rank(self):
        for n,k in [(0,0),(1,0),(1,1),(79,13),(67,60),(41,41)]:
            a=Allocation(['world','region',4],n,k)
            points=[a.count_range(i,i+1) for i in range(n)]
            self.assertEqual(sum(points),k)
            b=Allocation(a.key,n,k)
            ranges=[(i,j) for i in range(n+1) for j in range(i,n+1)]
            random.Random(42).shuffle(ranges)
            for i,j in ranges:self.assertEqual(b.count_range(i,j),sum(points[i:j]))
            for marked in (True,False):
                self.assertEqual([b.select(i,marked) for i in range(k if marked else n-k)],
                    [i for i,x in enumerate(points) if bool(x)==marked])

    def test_hypergeometric_distribution(self):
        # n=4, two marked, sample two: probability 1:4:1.
        counts=[0,0,0]
        for seed in range(12000):counts[hypergeometric(4,2,2,random.Random(seed))]+=1
        self.assertTrue(all(abs(actual-expected)<220 for actual,expected in zip(counts,[2000,8000,2000])))

    def test_sparse_binomial(self):
        self.assertEqual(sparse_binomial(1000000,0,'key'),0)
        self.assertEqual(sparse_binomial(10,1,'key'),10)
        result=[sparse_binomial(1000000,1e-6,i) for i in range(1000)]
        self.assertLess(abs(sum(result)-1000),100)
        self.assertEqual(result,[sparse_binomial(1000000,1e-6,i) for i in range(1000)])


class HistoryTests(unittest.TestCase):
    def test_longitudinal_identity(self):
        w=dict(seed=42,period=0,phase='ready',regions={'R':{'population':100}},pop_tracked=1)
        history.configure(w)
        initial=[history.person_at(w,'R',0,i) for i in range(100)]
        for p in range(8):
            history.record_opportunities(w)
            if p%4==3:
                n=w['regions']['R']['population'];closing=n+5
                history.record_flow(w,'R',n,closing,15,10,n)
                w['regions']['R']['population']=closing
            w['period']+=1
        history.audit(w,full=True)
        year1=[history.person_at(w,'R',4,i) for i in range(105)]
        year2=[history.person_at(w,'R',8,i) for i in range(110)]
        self.assertEqual(len({json.dumps(x,sort_keys=True) for x in year2}),110)
        self.assertEqual(year1[:90],[x for i,x in enumerate(initial) if history.query(w,'R',4,'death',i,i+1)['count']==0])
        self.assertEqual(year2[:95],[x for i,x in enumerate(year1) if history.query(w,'R',8,'death',i,i+1)['count']==0])
        before=copy.deepcopy(w)
        self.assertEqual(history.query(w,'R',8,'person',12),history.query(json.loads(json.dumps(w)),'R',8,'person',12))
        self.assertEqual(w,before)

    def test_same_forward_history_when_enabled_and_queried(self):
        base=engine.init(42,44,'full')
        results=[];journals=[]
        for enable in (False,True):
            w=copy.deepcopy(base);p=None;events=[]
            if enable:history.configure(w)
            with patch.object(engine,'EVENT_SINK',events.append):
                for i in range(8):
                    p,_=engine.step(w,p,novelty=False)
                    engine.audit(w,p)
                    if enable:
                        for r,row in w['regions'].items():
                            a=history.query(w,r,i+1,'opportunity')
                            split=a['size']//2
                            self.assertEqual(a['count'],history.query(w,r,i+1,'opportunity',0,split)['count']+
                                history.query(w,r,i+1,'opportunity',split,a['size'])['count'])
                if enable:
                    history.audit(w,full=True)
                    for r,row in w['regions'].items():
                        if row['population']:history.person_at(w,r,8,0)
                    w.pop(history.FIELD)
            results.append(w);journals.append(events)
        self.assertEqual(results[0],results[1]);self.assertEqual(journals[0],journals[1])


if __name__=='__main__':unittest.main()
