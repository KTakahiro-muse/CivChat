import random
import unittest

import names


class T(unittest.TestCase):
    def run_names(self,w,n):
        r=random.Random(1);out=[]
        for i in range(n):
            nm,_=names.choose(w,'東方その他',r);out.append(nm);w['children'][f'c{i}']={'name':nm}
        return out
    def test_unique(self):
        out=self.run_names({'actors':{},'children':{}},90)
        self.assertEqual(len(out),len(set(out)))
    def test_legacy_allows_duplicates(self):
        out=self.run_names({'actors':{},'children':{},'legacy_names':1},400)
        self.assertLess(len(set(out)),len(out))
    def test_rename_preserves_emotion_rows(self):
        class Api:
            site_region=staticmethod(lambda w,loc:'東方その他')
            rng=staticmethod(lambda w,key:random.Random(key))
            log=staticmethod(lambda w,kind,**f:None)
        old='東方その他・織物職人・N1'
        w={'actors':{'N1':dict(id='N1',type='person',name=old,location='x')},'children':{},
           'emotion_records':{'N1':[dict(name=old),dict(name='other')]}}
        names.ensure_actor(w,'N1',Api)
        new=w['actors']['N1']['name']
        self.assertNotEqual(new,old)
        self.assertEqual([r['name'] for r in w['emotion_records']['N1']],[old,'other'])
        self.assertIn(old,w['actors']['N1']['aliases'])
if __name__=='__main__':unittest.main()
