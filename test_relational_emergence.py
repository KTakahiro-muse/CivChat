import copy
import unittest
from unittest.mock import patch
import engine as e
import phenomena as ph
import relational_emergence as re

class Draw:
    def random(self):return 0.
    def uniform(self,a,b):return (a+b)/2

class RelationalEmergence(unittest.TestCase):
    def world(self):
        w=e.init(42,44);w['social_dynamics_version']=1;re.configure(w);e.begin(w)
        a='01'
        local=[k for k in w['actors'] if k!=a and w['actors'][k]['type']=='person' and w['actors'][k]['location']==w['actors'][a]['location']]
        b,c=local[:2]
        for i in (a,b,c):
            for j in (a,b,c):
                if i!=j:e.relation(w,i,j)['trust']=.98
        return w,a,b,c

    def pair(self,w,a,b,kind):
        ids=[]
        vectors=[{'social':.8},{'social':-.8} if kind=='compete' else {'drive':.8} if kind=='coexist' else {'social':.8}]
        for i,vec in enumerate(vectors):
            fid=ph.seed(w,a,'test',str(i),vec,.8);ids.append(fid)
            ph.state(w)['items'][fid]['members'][b]=dict(weight=.8,stance=1.,last=1)
            ph.state(w)['index'].setdefault(b,[]).append(fid)
        return '|'.join(sorted(ids)),ids

    def season(self,w,a,b,contacts=2):
        for _ in range(contacts):ph.contact(w,a,b,'social',e)
        ph.advance(w,e);w['period']+=1
        ph.audit(w)

    def test_positive_negative_neutral_need_multiple_seasons(self):
        for kind in ('compete','coexist','reinforce'):
            with self.subTest(kind=kind):
                w,a,b,_=self.world();key,parents=self.pair(w,a,b,kind)
                with patch.object(e,'rng',return_value=Draw()),patch.object(e,'first_random',return_value=.99):
                    self.season(w,a,b,contacts=8)
                    self.assertFalse(w['relational_emergence']['nodes'])
                    self.season(w,a,b)
                    self.assertFalse(w['relational_emergence']['nodes'])
                    self.season(w,a,b)
                fid=w['relational_emergence']['nodes'][key]
                q=ph.state(w)['items'][fid]
                self.assertEqual(q['relation']['direction'],kind)
                self.assertEqual(set(q['members']),{a,b})
                self.assertEqual(set(q['parents']),set(parents))
                self.assertEqual(q['relation']['observations'],3)
                self.assertEqual([x['period'] for x in q['relation']['evidence']],[1,2,3])
                self.assertIsNone(q['relation']['name'])

    def test_independent_after_parent_extinction_and_can_spread(self):
        w,a,b,c=self.world();key,parents=self.pair(w,a,b,'compete')
        with patch.object(e,'rng',return_value=Draw()):
            for _ in range(3):self.season(w,a,b)
        s=ph.state(w);fid=w['relational_emergence']['nodes'][key]
        q=s['items'][fid]
        for parent in parents:
            s['items'][parent].update(status='extinct',members={});s['active'].remove(parent)
        s['index']={a:[fid],b:[fid]}
        # Actual contacts transmit the child without needing any parent active.
        q['strength']=.8;q['attention']=.8;q['members'][a]['weight']=.8
        w['actors'][c]['preferences']['social']=1
        with patch.object(re,'maybe_name') as name:
            with patch.object(e,'rng',return_value=Draw()):self.season(w,a,c)
            name.assert_called()
        self.assertEqual(q['status'],'active')
        self.assertIn(c,q['members'])

    def test_gap_and_sign_change_reset_streak(self):
        w,a,b,_=self.world();key,_=self.pair(w,a,b,'compete');s=ph.state(w)
        re.observe(w,s,key,-.1,2,1,[a,b])
        re.observe(w,s,key,-.1,2,2,[a,b])
        re.observe(w,s,key,.1,2,3,[a,b])
        self.assertEqual(w['relational_emergence']['candidates'][key]['streak'],1)
        re.observe(w,s,key,.1,2,5,[a,b])
        self.assertEqual(w['relational_emergence']['candidates'][key]['streak'],1)

    def test_no_witness_no_promotion_and_replay(self):
        w,a,b,_=self.world();key,_=self.pair(w,a,b,'coexist')
        re.observe(w,ph.state(w),key,0,4,1,None)
        self.assertFalse(w['relational_emergence']['candidates'])
        v=copy.deepcopy(w)
        for x in (w,v):
            with patch.object(e,'rng',return_value=Draw()):
                for _ in range(3):self.season(x,a,b)
        self.assertEqual(w,v)

    def test_reuse_existing_positive_compound(self):
        w,a,b,_=self.world();key,parents=self.pair(w,a,b,'reinforce')
        s=ph.state(w);fid=ph.seed(w,a,'compound',key,{'social':.8},.8)
        s['items'][fid]['parents']=sorted(parents);s['derived']={key:fid}
        with patch.object(e,'rng',return_value=Draw()),patch.object(e,'first_random',return_value=.99):
            for _ in range(3):self.season(w,a,b)
        self.assertEqual(w['relational_emergence']['nodes'][key],fid)
        self.assertEqual(s['items'][fid]['relation']['level'],1)
        self.assertEqual(ph.summary(w)['relations']['reused'],1)

    def test_relation_can_form_a_second_level_with_an_independent_source(self):
        w,a,b,_=self.world();key,parents=self.pair(w,a,b,'coexist')
        with patch.object(e,'rng',return_value=Draw()):
            for _ in range(3):self.season(w,a,b)
        s=ph.state(w);fid=w['relational_emergence']['nodes'][key]
        other=ph.seed(w,a,'test','independent',{'drive':.5},.8)
        s['items'][other]['members'][b]=dict(weight=.8,stance=1.,last=4)
        s['items'][fid]['strength']=.8
        higher='|'.join(sorted((fid,other)))
        for j in range(4,7):re.observe(w,s,higher,.1,2,j,[a,b])
        from collections import defaultdict
        re.materialize(w,s,6,e,ph.seed,[],defaultdict(list))
        q=s['items'][w['relational_emergence']['nodes'][higher]]
        self.assertEqual(q['relation']['level'],2)
        self.assertEqual(set(q['relation']['roots']),set(parents)|{other})

    def test_naming_only_after_new_person_learns(self):
        import names
        w,a,b,_=self.world();key,_=self.pair(w,a,b,'coexist')
        with patch.object(e,'rng',return_value=Draw()):
            for _ in range(3):self.season(w,a,b)
        q=ph.state(w)['items'][w['relational_emergence']['nodes'][key]]
        region=next(iter(names.LIB['regions']))
        w['actors'][b]['identity']={'culture':region}
        re.maybe_name(w,q,[b],e,q['relation']['formed'])
        self.assertIsNone(q['relation']['name'])
        re.maybe_name(w,q,[b],e,q['relation']['formed']+1)
        self.assertTrue(q['relation']['name'])
        self.assertEqual(w['event_counts']['phenomenon_relation_named'],1)

    def test_ancestry_limits_and_independent_material(self):
        w,a,b,_=self.world();key,parents=self.pair(w,a,b,'coexist')
        with patch.object(e,'rng',return_value=Draw()):
            for _ in range(3):self.season(w,a,b)
        fid=w['relational_emergence']['nodes'][key];s=ph.state(w)
        self.assertEqual(re.ancestry(s['items'],fid),(set(parents),1))
        # The relationship between a node and its own source is not a new
        # independent phenomenon, even if they meet repeatedly.
        p=parents[0];pairkey='|'.join(sorted((p,fid)))
        for j in range(4,7):re.observe(w,s,pairkey,.1,2,j,[a,b])
        re.materialize(w,s,6,e,ph.seed,[],{})
        self.assertNotIn(pairkey,w['relational_emergence']['nodes'])

if __name__=='__main__':unittest.main()
