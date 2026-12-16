import os,random,unittest
from collections import Counter
import naming,names,causal_rules as cr,emergence,engine as e

R='リュセ'
def births(w,n,seed=1):
    r=random.Random(seed);w['actors']['p']=dict(id='p',market=R,name='ミラ・ヴァルド',identity=dict(culture=R,faith='無所属',commitment=.5,exposure={},faith_exposure={},name_exposure={},name_source='x'))
    w.setdefault('children',{});out=[]
    for i in range(n):
        nm,_=names.choose(dict(w,legacy_names=1),R,r,['p']);out.append(nm.split('・')[0])
    return Counter(out)

class Naming(unittest.TestCase):
    def setUp(self):os.environ.pop('CIVCHAT_NAMING_LEGACY',None)
    def test_default_matches_old_constants(self):
        p=naming.params({'actors':{}},R,names.LIB['regions'][R],[])
        self.assertEqual((p['kin'],p['fashion'],p['faith'],p['inherit']),(.6,.4,2.5,.92))
    def test_op_validates_and_is_portable(self):
        ok=dict(op='adjust_naming',field='kin',value=.2)
        cr.validate(dict(schema=2,rules=[dict(id='r',selector='origin',hours=1,cents=0,conditions=[dict(field='preference:learn',op='<',value=.7)],effects=[ok],outcome=dict(effect=0,minimum=.01))]))
        self.assertIn('adjust_naming',emergence.PORTABLE)
    def test_op_changes_region_within_limits(self):
        class Api:clamp=staticmethod(e.clamp)
        w={'actors':{'a':dict(id='a',market=R),'b':dict(id='b',market='ネルヴァ')}}
        for _ in range(20):cr.effect(w,{'id':'x'},{},{},Api,'a',None,dict(op='adjust_naming',field='kin',value=.2))
        self.assertEqual(naming.params(w,R,names.LIB['regions'][R],[])['kin'],2)
        self.assertEqual(naming.params(w,'ネルヴァ',names.LIB['regions']['ネルヴァ'],[])['kin'],.6)
    def test_kin_up_repeats_parent_name_more(self):
        lo,hi={'actors':{}},{'actors':{}}
        naming.adjust(lo,R,'kin',-.6,names.LIB['regions'][R]);naming.adjust(hi,R,'kin',1.4,names.LIB['regions'][R])
        self.assertGreater(births(hi,2400)['ミラ'],2*births(lo,2400)['ミラ'])
    def test_legacy_ignores_table(self):
        os.environ['CIVCHAT_NAMING_LEGACY']='1'
        try:
            w={'actors':{}};naming.adjust(w,R,'kin',1,names.LIB['regions'][R])
            self.assertEqual(naming.params(w,R,names.LIB['regions'][R],[])['kin'],.6)
        finally:os.environ.pop('CIVCHAT_NAMING_LEGACY')
if __name__=='__main__':unittest.main()
