import copy
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

import causal_opportunities as opaque
import conditional_history as history
import engine
import observation
import semantics
import political_history
import diplomacy


class CausalOpportunities(unittest.TestCase):
    def world(self):
        w=engine.init(42,44,'full')
        opaque.configure(w)
        return w

    def test_actual_market_and_conservation(self):
        w=self.world();engine.begin(w)
        history.record_opportunities(w)
        cash=copy.deepcopy(w['money'])
        for market in w['markets'].values():
            for row in market['industries'].values():row['output']=100000
            market['output']=sum(row['output'] for row in market['industries'].values())
        opaque.clear(w,engine)
        recs=w[opaque.FIELD]['records']
        self.assertTrue(recs)
        self.assertTrue(any(r['delta']>0 for r in recs.values()))
        self.assertTrue(any(r['delta']<0 for r in recs.values()))
        for region,market in w['markets'].items():
            self.assertEqual(market['output'],sum(row['output'] for row in market['industries'].values()))
            for k,row in market['industries'].items():
                delta=sum(r['delta'] for r in recs.values() if r['region']==region and r['commodity']==k)
                self.assertEqual(row['output'],100000+delta)
                self.assertTrue(80000<=row['output']<=120000)
        self.assertEqual(w['money'],cash)
        engine.soc.clear(w,engine.log)
        import real_economy
        flows=real_economy.clear(w,engine)
        for r,market in w['markets'].items():
            for k,row in market['industries'].items():self.assertEqual(flows[r][k]['production'],row['output'])
        self.assertEqual(w['money'],cash)

    def test_observation_and_interpretation_do_not_change_history(self):
        base=self.world();political_history.configure(base);diplomacy.configure(base)
        worlds=[];journals=[]
        for count,mode,interpret in [(0,'summary',False),(100,'full',True)]:
            w=copy.deepcopy(base);observation.configure(w,count,mode);observation.refresh(w,engine)
            journal=[];p=None
            with patch.object(engine,'EVENT_SINK',journal.append):
                for i in range(8):
                    p,_=engine.step(w,p,novelty=False);engine.audit(w,p)
                    if interpret:
                        for key in sorted(w[opaque.FIELD]['records']):
                            if key in w.get('opaque_interpretations',{}):continue
                            rec=opaque.get(w,key);before=copy.deepcopy(rec);seq=w['event_seq']
                            with self.assertRaises(ValueError):semantics.assign(w,'causal_opportunity',key,'bad','unsupported',['other'])
                            semantics.assign(w,'causal_opportunity',key,'name','仮称', [f"event:{rec['event_id']}"])
                            self.assertEqual(rec,before);self.assertEqual(w['event_seq'],seq)
                        for r in w['regions']:
                            q=history.query(w,r,i+1,'opportunity')
                            mid=q['size']//2
                            a=history.query(w,r,i+1,'opportunity',0,mid)
                            b=history.query(w,r,i+1,'opportunity',mid,q['size'])
                            self.assertEqual(q['activated_count'],a['activated_count']+b['activated_count'])
                            self.assertEqual(q['nonzero_count'],a['nonzero_count']+b['nonzero_count'])
                opaque.audit(w,full=True)
                self.assertTrue(w[opaque.FIELD]['records'])
            for e in journal:
                if e['kind']=='tracking':e.pop('observed',None)
            for k in ('events','tracked','observation','opaque_interpretations'):w.pop(k,None)
            w['config'].pop('log_mode')
            worlds.append(w);journals.append(journal)
        self.assertEqual(worlds[0],worlds[1]);self.assertEqual(journals[0],journals[1])

    def test_origin_digest_excludes_observational_claims(self):
        import adaptive,origin_archive
        for version in (1,2):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                origin_archive.configure(root,version)
                w={'period':4,'requests':[],'other':{'material':123}}
                base=[{'id':'I1'}];observed=[{'id':'I1'}]
                adaptive.capture(root,w,None,base)
                w['opaque_interpretations']={'CO:test':{'name':{'value':'仮説'}}}
                adaptive.capture(root,w,None,observed)
                self.assertEqual(base[0]['origin_snapshot'],observed[0]['origin_snapshot'])
                self.assertIn('opaque_interpretations',w)

    def test_causal_history_really_differs_from_passive_history(self):
        base=engine.init(42,44,'full');history.configure(base)
        active=copy.deepcopy(base);opaque.configure(active)
        engine.step(base,novelty=False);engine.step(active,novelty=False)
        self.assertNotEqual(base['market_history'],active['market_history'])
        self.assertEqual(base[history.FIELD]['regions'].keys(),active[history.FIELD]['regions'].keys())
        for r in base['regions']:
            self.assertEqual(base[history.FIELD]['regions'][r]['opportunities'][0]['count'],
                             active[history.FIELD]['regions'][r]['opportunities'][0]['count'])


if __name__=='__main__':unittest.main()
