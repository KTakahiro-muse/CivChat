import unittest,copy,random
from unittest.mock import patch
import engine as e,phenomena as ph,ordinary_innovation as oi,governance as gov,contracts,causal_rules as cr,research_graph as rg,institutions as inst
class Test59(unittest.TestCase):
    def world(self):
        w=e.init(42,44);w['social_dynamics_version']=1;e.begin(w)
        return w
    def pair(self,w):
        ids=[k for k,a in w['actors'].items() if e.live(a) and a['type']=='person']
        a=ids[0];b=next(k for k in ids[1:] if w['actors'][k]['location']==w['actors'][a]['location'])
        e.relation(w,a,b)['trust']=.95;e.relation(w,b,a)['trust']=.95
        return a,b
    def test_real_contact_and_deterministic(self):
        w=self.world();a,b=self.pair(w)
        f=ph.seed(w,a,'latent','example',{'social':1},.20)
        self.assertEqual(set(ph.state(w)['items'][f]['members']),{a})
        v=copy.deepcopy(w)
        class Draw:
            def random(self):return .08
            def uniform(self,a,b):return (a+b)/2
        for x in (w,v):
            with patch.object(e,'rng',return_value=Draw()):
                for _ in range(6):
                    ph.contact(x,a,b,'social',e);ph.advance(x,e);x['period']+=1
        self.assertEqual(w['phenomena'],v['phenomena'])
        self.assertEqual(w['phenomena']['items'][f]['peak_members'],2)
        self.assertTrue(all(0<=x['strength']<=1 for x in w['phenomena']['items'].values()))
    def test_no_contact_no_spread(self):
        w=self.world();a,b=self.pair(w);f=ph.seed(w,a,'latent','L',{'drive':1},.1)
        for _ in range(5):ph.advance(w,e);w['period']+=1
        self.assertEqual(ph.state(w)['items'][f]['peak_members'],1)
    def test_shared_source_and_annotation(self):
        w=self.world();a,b=self.pair(w)
        for i,k in enumerate((a,b)):
            ph.latent_source(w,dict(actor=k,id='L'+str(i),magnitude=.5,entity='U1',effects=[dict(channel='hours',before=10,after=20)]),e)
        s=ph.state(w);self.assertEqual(len(s['items']),1)
        f=next(iter(s['items']));q=s['items'][f];self.assertEqual(set(q['members']),{a,b})
        before=copy.deepcopy(q);ph.annotate(w,f,'unresolved interpretation')
        self.assertEqual({k:v for k,v in q.items() if k!='annotation'},before)
        with self.assertRaises(ValueError):ph.annotate(w,f,'rewrite')
    def test_cash_loan_and_default(self):
        w=self.world();a,b=self.pair(w);total=sum(w['money'].values());old=e.amount(w,b)
        self.assertTrue(contracts.cash_loan(w,e,a,b,100,1))
        self.assertEqual(e.amount(w,b),old+100)
        self.assertFalse(contracts.cash_loan(w,e,a,b,100,1))
        w['period']+=1;contracts.settle(w,e)
        self.assertEqual(next(iter(w['contracts'].values()))['status'],'paid')
        self.assertEqual(sum(w['money'].values()),total)
    def test_dissolution_conserves_money(self):
        w=self.world();a,b=self.pair(w);inst.found(w,a,'g',dict(op='organize',kind='mutual_aid',dues_cents=10),e.log)
        g=w['institutions']['g'];g['members']=[a,b];g['contributions']={a:100,b:300}
        e.pay(w,a,g['account'],100,'test');e.pay(w,b,g['account'],300,'test')
        before=e.amount(w,a),e.amount(w,b);total=sum(w['money'].values())
        gov.close(w,e,'g',g,'test')
        self.assertEqual((e.amount(w,a),e.amount(w,b)),(before[0]+100,before[1]+300));self.assertEqual(sum(w['money'].values()),total)
    def test_motion_requires_members_and_vote(self):
        w=self.world();a,b=self.pair(w);inst.found(w,a,'g',dict(op='organize',kind='mutual_aid',dues_cents=10),e.log)
        g=w['institutions']['g'];self.assertFalse(gov.propose(w,e,b,'g','dues',20,'test'))
        g['members'].append(b);self.assertTrue(gov.propose(w,e,b,'g','dues',20,'test'))
        self.assertEqual(g['dues'],10);w['period']+=1;gov.vote(w,e,'g',g)
        self.assertIn(g['motions'][0]['status'],('passed','rejected'))
    def test_causal_activity_and_node(self):
        w=self.world();a,b=self.pair(w)
        rec={'id':'1:'+a,'actor':a,'period':0}
        act=next(x for x in e.LIB if x not in w['actors'][a]['special'] and x not in ('work','production'))
        spec={'schema':2,'rules':[{'id':'practice','selector':'origin','effects':[{'op':'enable_activity','activity':act}],'outcome':{'effect':0,'minimum':1}}]}
        cr.validate(spec);cr.run(w,None,rec,{},e,spec)
        self.assertIn(act,w['actors'][a]['optional_activities'])
        ef={'op':'research_node','axis':'improved_readout','requires':{'efficiency':1},'base_cost':12000,'base_evidence':4,'design':'efficiency','effect':'preparation'}
        w['early_mining_version']=1;w['mining_lab']={'tech':{k:0 for k in rg.DEFAULT}};w['mining_authorized']=[a];w['actors'][a]['evidence']=['test']
        self.assertTrue(rg.register_node(w,e,a,ef,'test'));self.assertEqual(w['mining_lab']['tech']['improved_readout'],0)
        self.assertIn('improved_readout',rg.definitions(w['mining_lab']))
        self.assertFalse(rg.register_node(w,e,a,ef,'test'))
    def test_competing_research_voices(self):
        w=self.world();a,b=self.pair(w)
        lab={'tech':{k:0 for k in rg.DEFAULT},'trials':[]}
        w['mining_lab']=lab;w['mining_authorized']=[a,b]
        self.assertGreater(rg.advocate(w,e,a,'resolution',2),0)
        self.assertGreater(rg.advocate(w,e,b,'resolution',-.5),0)
        rg.update_agenda(w,e,lab,0);x=lab['research_priorities']['resolution']
        self.assertLess(x,2)
        rg.update_agenda(w,e,lab,6)
        self.assertLess(abs(lab['research_priorities']['resolution']),abs(x))
    def test_dormancy_revival_from_real_recurrence(self):
        w=self.world();a,b=self.pair(w)
        row=dict(actor=a,id='L1',entity='U',magnitude=.2,effects=[dict(channel='hours',before=10,after=20)])
        ph.latent_source(w,row,e);q=next(iter(ph.state(w)['items'].values()))
        q['strength']=.01;q['status']='dormant';q['dormant_since']=1
        ph.latent_source(w,{**row,'id':'L2','actor':b},e)
        self.assertEqual(q['status'],'active');self.assertEqual(q['cycles'],1)
    def test_replica_only_after_paid_installment(self):
        import early_mining as early,research_finance as finance
        w=self.world();owner='09';a=w['actors'][owner];a['hours']=400
        p,_,_=early.example(seed=42);d=p.devices['D001']
        operators=list(d.operators);lab={'trials':[{'status':'observed'} for _ in range(12)],'replica_paid':599900,'maintained':{},'spent':{},'research_priorities':{'replication':1}}
        w['money'].setdefault(finance.ACCOUNT,0)
        e.pay(w,e.BG,finance.ACCOUNT,300000,'test research funding')
        before=sum(w['money'].values())
        early.fund_replica(w,p,e,lab,d,operators,owner,a,e.amount(w,finance.ACCOUNT),lambda n,kind:finance.spend(w,e,lab,n,kind))
        self.assertEqual(set(p.devices),{'D001','D002'});self.assertEqual(lab['spent']['replica'],100)
        self.assertEqual(lab['replica_paid'],0);self.assertEqual(sum(w['money'].values()),before)
        self.assertEqual(p.devices['D002'].horizon,d.horizon);p.audit()
    def test_old_state_not_enabled(self):
        w=e.init(42,44);e.begin(w);a,b=self.pair(w)
        self.assertIsNone(ph.seed(w,a,'latent','x',{'social':1},.2))
        ph.advance(w,e);self.assertNotIn('phenomena',w)
if __name__=='__main__':unittest.main()
