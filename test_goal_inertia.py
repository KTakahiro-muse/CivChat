import os,random,unittest
import goal_inertia as gi
class Api:
    @staticmethod
    def rng(w,key):return random.Random(key)
class GoalInertia(unittest.TestCase):
    def setUp(self):
        os.environ.pop('CIVCHAT_GOAL_INERTIA_LEGACY',None)
        self.w={'actors':{'a':dict(id='a')},'period':3};self.s=dict(goal='rest')
    def test_flag(self):
        self.assertTrue(gi.on());os.environ['CIVCHAT_GOAL_INERTIA_LEGACY']='1'
        try:self.assertFalse(gi.on())
        finally:os.environ.pop('CIVCHAT_GOAL_INERTIA_LEGACY')
    def test_no_goal_no_bonus_no_state(self):
        s={'goal':None};self.assertEqual(gi.bonus(self.w,'a',s,Api),0.);self.assertNotIn('inertia',s)
    def test_bonus_follows_commit_and_person(self):
        s=self.s;s['commit']=1.;hi=gi.bonus(self.w,'a',s,Api);s['commit']=.2;lo=gi.bonus(self.w,'a',s,Api)
        self.assertGreater(hi,lo);self.assertTrue(.5<=s['inertia']<=1.5)
        self.assertEqual(gi.bonus(self.w,'a',s,Api),lo)  # stable
    def test_mourning_interrupts(self):
        s=self.s;s['commit']=1.;base=gi.bonus(self.w,'a',s,Api)
        self.w['mourning']={'a':dict(level=.8,period=3,of=['x'])}
        self.assertLess(gi.bonus(self.w,'a',s,Api),base*.3)
    def test_commit_rules(self):
        s=dict(goal='rest',commit=.5);gi.after(s,False,True);self.assertAlmostEqual(s['commit'],.7)
        gi.after(s,False,False);self.assertAlmostEqual(s['commit'],.3)
        gi.after(s,False,False);gi.after(s,False,False);self.assertEqual(s['commit'],0.)
        gi.after(s,True,True);self.assertEqual(s['commit'],gi.START)
if __name__=='__main__':unittest.main()
