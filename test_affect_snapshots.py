import copy
import unittest

import affect_dynamics as d
import engine as e


class AffectSnapshots(unittest.TestCase):
    def setUp(self):
        self.w=e.init(1,100)
        self.w.update(emotion_version=1,affect_dynamics_version=1)

    def test_period_end(self):
        w=self.w
        for season in range(1,4):
            e.step(w)
            people={k for k,a in w['actors'].items() if e.live(a) and a['type']=='person'}
            self.assertTrue(people)
            self.assertEqual(set(w['affect_snapshots'][str(season)]),people)
        self.assertEqual(set(w['affect_snapshots']),{'1','2','3'})

    def test_values_and_state(self):
        w=self.w
        w['actors']['02']['alive']=False
        w['affect_state']={'01':dict(vector={dim:(i+1)/9 for i,dim in enumerate(d.DIMS)},last_period=0)}
        before=copy.deepcopy(w)
        expected=[round(d.snapshot(w,'01')[dim],4) for dim in d.DIMS]
        d.record_snapshots(w)
        rows=w.pop('affect_snapshots')['1']
        self.assertEqual(rows['01'],expected)
        self.assertNotIn('02',rows)
        self.assertEqual(w,before)

    def test_trajectory(self):
        w=self.w
        self.assertEqual(d.trajectory(w,'01'),[])
        w['affect_snapshots']={'10':{'01':[.5]*7},'3':{},'2':{'01':[.2]*7}}
        self.assertEqual(d.trajectory(w,'01'),[(2,dict.fromkeys(d.DIMS,.2)),(10,dict.fromkeys(d.DIMS,.5))])
        self.assertEqual(d.trajectory(w,'unknown'),[])

    def test_disabled(self):
        self.w['affect_dynamics_version']=0
        e.step(self.w)
        self.assertNotIn('affect_snapshots',self.w)
