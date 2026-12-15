import unittest
import engine as e
import society as s
import community as c

class Community(unittest.TestCase):
    def setUp(self):
        self.w=e.init(40001,44,'full')
        e.begin(self.w)

    def make_right(self,k):
        w=self.w
        w['actors'][k]['skills']['research']=1
        for _ in range(2):
            oid=e.make(w,k,'research_report','new',1,100)
            s.research(w,k,oid,e.log)
        return oid

    def license(self,k,j):
        e.relation(self.w,k,j)['trust']=.95
        s.bargain(self.w,k,j,None,e.pay,e.log)

    def transfer(self):
        w=self.w
        for j in w['neighbors']['01']:w['ties']['01:'+j]['trust']=.4
        e.relation(w,'01','03').update(kind='family',trust=1,affinity=1)
        w['actors']['01']['alive']=False
        s.inherit(w,'01',e.pay,e.log,e.live)
        e.audit(w)

    def test_vote(self):
        w=self.w
        for k in ('01','02','03','04'):
            w['actors'][k]['preferences']['social']=int(k in ('01','02'))
        oid=self.make_right('01')
        self.license('01','02')
        self.transfer()
        self.license('03','04')
        g=w['guilds'][oid]
        self.assertEqual(set(g['members']),{'02','03','04'})
        self.assertEqual(g['fee'],150)
        g['members'].append('01')
        with self.assertRaises(AssertionError):e.audit(w)

    def test_dormant_right(self):
        w=self.w
        self.make_right('03')
        oid=self.make_right('01')
        self.transfer()
        self.assertNotEqual(w['actors']['03']['method'],oid)
        self.license('03','04')
        self.assertEqual(w['actors']['04']['method'],oid)

    def test_fiscal(self):
        w=self.w
        for k in c.PUBLIC:
            r=w['actors'][k]['market']
            self.assertEqual(w['markets'][r]['capacity'],sum(round(x['finances']['annual_receipts']*25)
                for j,x in w['actors'].items() if j not in c.PUBLIC and x['market']==r))
            before=w['markets'][r]['output']
            e.activity(w,k,'production')
            self.assertEqual(before,w['markets'][r]['output'])

    def test_real_evidence(self):
        w=self.w;p=None
        for _ in range(12):p,_=e.step(w,p)
        e.audit(w,p)
        self.assertGreater(w['event_counts']['plan_research'],0)
        self.assertGreater(w['event_counts']['plan_investment'],0)
        self.assertTrue(all(i['value']!=i['realized'] for i in w['device']['new_original_records']))

    def test_constitution(self):
        votes=[(True,False),(False,True),(False,True)]
        self.assertTrue(c.decide('majority',votes,False))
        self.assertFalse(c.decide('dual',votes,False))
        self.assertFalse(c.decide('crown',votes,False))

    def test_trust(self):
        w=self.w
        c.child(w,'01','02',17,e.log)
        cid=list(w['children'])[-1]
        self.transfer()
        self.assertGreater(w['money'][cid],0)
        c.year(w,e.rng,e.pay,e.log,e.relation,e.new_adult,e.live)
        self.assertEqual(w['money'][cid],0)
        k=w['children'][cid]['adult']
        self.assertEqual(w['actors'][k]['parents'],['01','02'])
        self.assertEqual(w['actors'][k]['age'],18)
        e.audit(w)
