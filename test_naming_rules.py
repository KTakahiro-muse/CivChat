import os,random,unittest
import names,naming,naming_rules as nr

def run(region,n,seed=1,**w0):
    w=dict(actors={},children={},**w0);r=random.Random(seed);out=[]
    for i in range(n):
        nm,_=names.choose(w,region,r);out.append(nm);w['children'][f'c{i}']={'name':nm}
    return out

class Rules(unittest.TestCase):
    def setUp(self):
        for k in('CIVCHAT_NAMING_RULES','CIVCHAT_NAMING_LEGACY'):os.environ.pop(k,None)
    def test_marker_makes_every_name_unique_without_pool_room(self):
        out=run('東方その他',400,naming_rules=1)
        self.assertEqual(len(out),len(set(out)))
        self.assertTrue(any(n.endswith('〔二世〕') for n in out))
    def test_parts_ignore_marker(self):
        self.assertEqual(nr.parts('ミラ・ヴァルド〔三世〕'),['ミラ','ヴァルド'])
    def test_default_is_off(self):
        self.assertFalse(nr.on({}))
        self.assertFalse(any('〔' in n for n in run('東方その他',90)))
    def test_legacy_env_wins(self):
        os.environ['CIVCHAT_NAMING_LEGACY']='1'
        self.assertFalse(nr.on({'naming_rules':1}))
    def test_deterministic(self):
        self.assertEqual(run('東方その他',60,naming_rules=1),run('東方その他',60,naming_rules=1))
if __name__=='__main__':unittest.main()
