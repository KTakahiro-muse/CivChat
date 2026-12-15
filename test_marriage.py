import os,unittest
import marriage,causal_rules as cr,emergence,engine as e

class Marriage(unittest.TestCase):
    def setUp(self):
        os.environ.pop('CIVCHAT_MARRIAGE_LEGACY',None)
        self.w={'actors':{'a':dict(id='a',market='R')},'marriage':{}}
        self.a=self.w['actors']['a']
    def test_default_table(self):
        self.assertEqual(marriage.params(self.w,self.a),(.35,.08))
    def test_legacy_flag(self):
        os.environ['CIVCHAT_MARRIAGE_LEGACY']='1'
        try:
            marriage.adjust(self.w,'R','trust',.1)
            self.assertEqual(marriage.params(self.w,self.a),(.45,.08))
        finally:os.environ.pop('CIVCHAT_MARRIAGE_LEGACY')
    def test_op_validates_and_is_portable(self):
        ok=dict(op='adjust_marriage',field='rate',value=.02)
        cr.validate(dict(schema=2,rules=[dict(id='r',selector='origin',hours=1,cents=0,conditions=[dict(field='preference:learn',op='<',value=.7)],effects=[ok],outcome=dict(effect=0,minimum=.01))]))
        self.assertIn('adjust_marriage',emergence.PORTABLE)
    def test_op_changes_region_only_within_limits(self):
        class Api:clamp=staticmethod(e.clamp)
        w=self.w;w['actors']['b']=dict(id='b',market='S')
        d=cr.effect(w,{'id':'x'},{},{},Api,'a',None,dict(op='adjust_marriage',field='trust',value=-.1))
        self.assertAlmostEqual(d,.1);self.assertEqual(marriage.params(w,self.a)[0],.25)
        self.assertEqual(marriage.params(w,w['actors']['b'])[0],.35)
        for _ in range(5):cr.effect(w,{'id':'x'},{},{},Api,'a',None,dict(op='adjust_marriage',field='trust',value=-.1))
        self.assertEqual(marriage.params(w,self.a)[0],.2)
    def test_family_norm_shifts_params(self):
        w=self.w;w['life_version']=1
        import ordinary_innovation as oi
        oi.norm_bias=lambda w,k,act:.1 if act=='family' else 0
        try:
            t,r=marriage.params(w,self.a)
        finally:
            import importlib;importlib.reload(oi)
        self.assertAlmostEqual(t,.30);self.assertAlmostEqual(r,.08*1.3)
if __name__=='__main__':unittest.main()
