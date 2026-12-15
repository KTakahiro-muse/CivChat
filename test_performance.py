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
if __name__=='__main__':unittest.main()
