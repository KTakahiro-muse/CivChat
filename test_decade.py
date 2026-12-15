import unittest
import engine as e,evolution as evo,talent,mining_lab as ml
class Decade(unittest.TestCase):
 def test_quota_and_pool(self):
  w=e.init(7,1000);w['period']=40;w['genius_pool_version']=1;w['annual_innovation_quota']=22;e.begin(w)
  for p in range(41,45):
   w['period']=p;evo.pool_requests(w,e)
   live=[k for k,a in w['actors'].items() if e.live(a)]
   self.assertEqual(len(w['genius_pool']),round(len(live)*.02))
   for q in w['requests']:
    if q['status']=='pending':
     self.assertIn(q['actor'],w['genius_pool']);q['status']='test';w['pending_actors'].pop(q['actor'])
  self.assertEqual(len(w['genius_allocation']['11']['assigned']),22)
  self.assertTrue('01' in w['genius_pool'] and '02' in w['genius_pool'])
 def test_report_snapshot(self):
  w=e.init(7,44)
  w['mining_lab']={'tech':{'efficiency':1},'trials':[],'upgrades':[],'spent':{},'training':{}}
  r=ml.summary(w,None);w['mining_lab']['tech']['efficiency']=2
  self.assertEqual(r['tech']['efficiency'],1)
if __name__=='__main__':unittest.main()
