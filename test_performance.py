"""Regression checks for lossless hot-path optimizations."""
import json,random,unittest
import engine,emotions
class PerformanceRegression(unittest.TestCase):
    def test_first_draw_and_promoted_rng(self):
        for seed in (0,1,-1,'40001','別世界'):
            w={'seed':seed}
            for key in ('affect-v2','引用"\n','😀:雪',*map(str,range(50))):
                slow=engine.rng(w,key);fast=engine.quick_rng(w,key)
                self.assertEqual(slow.random(),fast.random())
                promoted=engine.promote_rng(fast)
                self.assertEqual(slow.getstate(),promoted.getstate())
                self.assertEqual(slow.sample(range(500),12),promoted.sample(range(500),12))
                self.assertEqual(slow.random(),promoted.random())
    def test_stream_keys(self):
        for parts in [('domain',1,None,True,False,'日本語'),('a"b','\n','\\','😀',-2),('x',{'a':[1,2.3]},2.3),('empty','')]:
            expected=json.dumps(list(parts),ensure_ascii=False,separators=(',',':'))
            self.assertEqual(expected,engine._stream_parts(parts))
            w={'period':7};self.assertEqual(engine.stream_key(w,*parts[:1],*parts[1:]),f'stream:7:{expected}:1')
            self.assertEqual(engine.stream_key(w,*parts[:1],*parts[1:]),f'stream:7:{expected}:2')
    def test_trait_cache_seed_and_actor(self):
        for seed in ('A','B'):
            for k in ('01','02'):
                r=engine.rng({'seed':seed},f'affect-trait-v1:{k}')
                expected=tuple((x,.20+.80*r.random()) for x in emotions.ALL)
                self.assertEqual(expected,emotions._base_traits(seed,k,engine.rng))
                mutable=dict(expected);mutable[emotions.ALL[0]]=9
                self.assertEqual(expected,emotions._base_traits(seed,k,engine.rng))
    def test_batched_affect_matches_individual_and_refreshes(self):
        import affect_dynamics as affect
        k='A';activities=['work','learn','social','rest','create']
        for enabled in (0,1):
            for social in (0,1):
                w=dict(period=12,affect_dynamics_version=enabled,emotion_version=1,
                    social_dynamics_version=social,actors={k:{'location':'港'}},
                    affect_state={k:{'vector':dict(zip(affect.DIMS,[.1,-.5,.2,.3,-.4,.6,.8])),
                                     'last_period':10,'decay':.71}},
                    attributions={k:{key:{'vector':[.13,-.6,.07,.4,-.1,.8,.01], 'last':11+i%2}
                        for i,key in enumerate(['self','activity:work','activity:learn','place:港'])}},
                    phenomena={'bias':{k:dict.fromkeys(affect.DIMS,.025)}})
                for _ in range(3):
                    expected=[affect.decision_snapshot(w,k,activity=x) for x in activities]
                    self.assertEqual(expected,affect.decision_snapshots(w,k,activities))
                    w['attributions'][k]['self']['vector'][0]+=.4
                    w['affect_state'][k]['vector']['drive']-=.1
                    w['period']+=1
    def test_ownership_batch_matches_original_and_refreshes(self):
        import reforms as rf
        a=dict(type='person',occupation='maker',known_objects=['i1','i2','i3','i4'],
               inventory={'i2':1},finances={'annual_expenses':0},preferences={'work':.7})
        equip=dict(scope='maker',target='work',effect='equipment')
        def obj(kind,topic,owner,units,**kw):
            return dict(kind=kind,topic=topic,owner=owner,units=units,**kw)
        objects={'i1':obj('publication','news','A',2),'i2':obj('equipment','lathe','B',0,function=equip),
                 'i3':obj('publication','story','B',2),'i4':obj('equipment','drill','A',0,function=equip)}
        w=dict(actors={'A':a},money={'A':1000},objects=objects)
        def original(o):
            owned=[objects[i] for i in a['known_objects'] if rf.owns(w,'A',i)]
            if any(x['topic']==o['topic'] and x['kind']==o['kind'] for x in owned):return 0
            if o['kind']=='equipment':
                if any(x['kind']=='equipment' and rf.compatible(x,a) and x.get('function',{}).get('target')==o.get('function',{}).get('target') for x in owned):return 0
                return round(360*(.5+.7))
            return round(110*(.5+.4))
        candidates=[*objects.values(),obj('equipment','new','B',1,function=equip),obj('publication','other','B',1)]
        for _ in range(2):
            index=rf.ownership_index(w,'A')
            for o in candidates:
                self.assertEqual(original(o),rf.willingness(w,'A',o))
                self.assertEqual(original(o),rf.willingness(w,'A',o,index))
            a['inventory']['i2']=0;objects['i3']['owner']='A'
if __name__=='__main__':unittest.main()
