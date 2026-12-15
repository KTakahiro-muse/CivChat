import copy
import os
import unittest
from unittest.mock import patch
from hashlib import sha256
import engine as e
import phenomena as ph
import institutions as inst
import governance as gov
import ordinary_innovation as oi
import structural_evolution as se

class Draw:
    def random(self):return 0.
    def uniform(self,a,b):return (a+b)/2
    def choice(self,items):return items[0]
    def sample(self,items,n):return list(items)[:n]

class StructuralEvolution(unittest.TestCase):
    def world(self):
        w=e.init(42,44);w['social_dynamics_version']=1;se.configure(w);e.begin(w)
        return w

    def pair(self,w):
        a='01';b=next(k for k in w['actors'] if k!=a and w['actors'][k]['type']=='person' and w['actors'][k]['location']==w['actors'][a]['location'])
        e.relation(w,a,b)['trust']=.95;e.relation(w,b,a)['trust']=.95
        return a,b

    def test_new_and_recurring_pairs_are_separate(self):
        w=self.world();a,b=self.pair(w)
        for i in range(2):
            fid=ph.seed(w,a,'test',str(i),{'social':.8},.8)
            q=ph.state(w)['items'][fid];q['members'][b]=dict(weight=.8,stance=1.,last=1)
            ph.state(w)['index'].setdefault(b,[]).append(fid)
        for expected in ('new_pairs','recurring_pairs'):
            ph.contact(w,a,b,'social',e);ph.contact(w,a,b,'social',e)
            ph.advance(w,e);w['period']+=1
            summary=ph.summary(w)['interactions']
            self.assertEqual(summary[expected],1)
            self.assertEqual(summary['evaluated_pairs'],1)
            self.assertEqual(summary['contacts'],2)
            self.assertEqual(summary['reinforce'],1)
        self.assertEqual(w['event_counts']['phenomenon_interaction'],2)
        ph.audit(w)

    def test_metrics_only_does_not_change_legacy_dynamics_or_event_sequence(self):
        w=self.world();w.pop('structural_evolution_version')
        a,b=self.pair(w)
        for i in range(2):
            fid=ph.seed(w,a,'test',str(i),{'social':.8},.8)
            ph.state(w)['items'][fid]['members'][b]=dict(weight=.8,stance=1.,last=1)
            ph.state(w)['index'].setdefault(b,[]).append(fid)
        v=copy.deepcopy(w);se.configure_metrics(v)
        for x in (w,v):
            ph.contact(x,a,b,'social',e);ph.contact(x,a,b,'social',e);ph.advance(x,e)
        self.assertEqual(ph.summary(v)['interactions']['evaluated_pairs'],1)
        v['phenomena']['history'][-1].pop('interactions')
        v.pop('interaction_metrics_version')
        self.assertEqual(w,v)

    def test_attention_reserves_places_without_exceeding_cap(self):
        w=self.world();k='01'
        items={str(i):dict(born=i,members={k:dict(weight=1-i/30)}) for i in range(24)}
        result=se.attention_index(items,k,list(items),1,e,w)
        self.assertEqual(len(set(result)),12)
        self.assertEqual(result[:8],list(map(str,range(8))))
        self.assertEqual(result[8:10],['23','22'])
        self.assertEqual(result,se.attention_index(items,k,list(reversed(items)),1,e,w))

    def test_governance_proposes_access_change_after_exclusion(self):
        w=self.world();a,b=self.pair(w)
        inst.found(w,a,'g',dict(op='organize',kind='knowledge_commons',dues_cents=10),e.log)
        g=w['institutions']['g'];g['members']=[a,b]
        w['actors'][a]['solidarity']=.95
        g['history']=[dict(contributors=2,transfers=1,distributed=0,balance=10,blocked_trust=3)]
        gov.endogenous_motion(w,e,'g',g,[a,b],Draw())
        self.assertEqual(g['motions'][0]['field'],'join_trust')
        self.assertEqual(g['motions'][0]['value'],.40)
        gov.endogenous_motion(w,e,'g',g,[a,b],Draw())
        self.assertEqual(len(g['motions']),1)
        self.assertEqual(gov.settings(g)['join_trust'],.45)

    def test_rival_needs_members_dissatisfaction_and_preserves_assets(self):
        w=self.world();a,b=self.pair(w)
        inst.found(w,a,'g',dict(op='organize',kind='practice_network',practice='rest',dues_cents=20),e.log)
        g=w['institutions']['g'];g['members']=[a,b]
        for k in (a,b):
            w['actors'][k]['preferences']['rest']=.9
            w['actors'][k]['hours']=100
        w['ordinary_coordination']={'sequence':0,'last':{k:w['period']+1 for k in w['actors'] if k!=a}}
        g['history']=[dict(contributors=2,transfers=0,distributed=0,balance=20)]*3
        total=sum(w['money'].values())
        with patch('trends.signals',return_value=[dict(activity='rest',peers=[dict(id=b)])]),patch.object(oi,'afford',return_value=True),patch.object(e,'rng',return_value=Draw()):
            oi.propose_groups(w,e)
        new=w['institutions']['ordinary:1']
        self.assertEqual(new['alternative_of'],'g')
        self.assertEqual(new['dues'],10)
        self.assertEqual(set(new['members']),{a,b})
        self.assertFalse(g['members'])
        self.assertFalse(se.can_rejoin(g,a,w['period']+1))
        self.assertTrue(se.can_rejoin(g,a,w['period']+5))
        self.assertEqual(sum(w['money'].values()),total)

    def test_recursive_norm_and_archived_ancestor(self):
        w=self.world();k='01';a=w['actors'][k]
        a['life']={'beliefs':{i:dict(confidence=.95,stance=1.) for i in ('a','b')}}
        a['identity']={'culture':'test'}
        w['ordinary_norms']={i:dict(id=i,activity=act,first=1) for i,act in [('a','learn'),('b','social'),('c','rest')]}
        for j,v in w['actors'].items():
            if j!=k:v.pop('life',None)
        ab='norm:'+sha256(b'a|b').hexdigest()[:20]
        abc='norm:'+sha256(b'a|b|c').hexdigest()[:20]
        with patch.dict(os.environ,{'CIVCHAT_NORM_COMPOSITE_CAP':'1'}),patch.object(e,'rng',return_value=Draw()):
            oi.combine_norms(w,e)
            self.assertIn(ab,w['ordinary_norms'])
            a['life']['beliefs']={ab:a['life']['beliefs'][ab],'c':dict(confidence=.95,stance=1.)}
            w['period']+=4
            oi.combine_norms(w,e)
        self.assertIn(abc,w['ordinary_norms'])
        self.assertEqual(w['ordinary_norms'][abc]['leaves'],['a','b','c'])
        self.assertIn(ab,w['ordinary_norm_archive'])
        self.assertIn(ab,w['ordinary_norms'][abc]['parents'])

    def test_institution_support_only_existing_holders_and_real_benefit(self):
        w=self.world();a,b=self.pair(w)
        fid=ph.seed(w,a,'test','group',{'social':.8},.08)
        q=ph.state(w)['items'][fid]
        ph.institution_support(w,{'phenomenon':fid},'g',[a,b],0,0,e.log)
        self.assertEqual(q['strength'],.08)
        ph.institution_support(w,{'phenomenon':fid},'g',[a,b],1,0,e.log)
        self.assertGreater(q['strength'],.08)
        self.assertEqual(set(q['members']),{a})
        self.assertEqual(w['event_counts']['phenomenon_institution_supported'],1)

    def test_compound_can_be_reinforced_but_not_duplicated(self):
        w=self.world();a,b=self.pair(w)
        c=next(k for k in w['actors'] if k not in (a,b) and e.live(w['actors'][k]))
        ids=[]
        for i in range(2):
            fid=ph.seed(w,a,'test',str(i),{'social':.8},.8);ids.append(fid)
            q=ph.state(w)['items'][fid]
            for k in (b,c):q['members'][k]=dict(weight=.8,stance=1.,last=1)
        s=ph.state(w);key='|'.join(sorted(ids))
        with patch.object(e,'first_random',return_value=0.):
            s['links'][key]=4
            ph.advance(w,e)
            child=s['derived'][key]
            w['period']+=4
            # A new real overlap after the cooldown. Keep the same parent identity.
            for fid in ids:
                q=s['items'][fid];q['strength']=.8
                for k in (a,b,c):q['members'][k]=dict(weight=.8,stance=1.,last=5)
            s['links'][key]=4
            ph.advance(w,e)
        self.assertEqual(s['derived'][key],child)
        self.assertEqual(ph.summary(w)['interactions']['compound_reinforced'],1)
        ph.audit(w)

    def test_legacy_unchanged_and_configuration_idempotent(self):
        w=e.init(42,44)
        self.assertFalse(se.enabled(w))
        with self.assertRaises(ValueError):se.configure(w)
        w['social_dynamics_version']=1;se.configure(w)
        before=copy.deepcopy(w);se.configure(w);self.assertEqual(w,before)

if __name__=='__main__':unittest.main()
