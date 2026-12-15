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
if __name__=='__main__':unittest.main()
