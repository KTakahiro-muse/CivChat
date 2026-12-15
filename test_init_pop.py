import os
import statistics
import unittest
from collections import Counter

import engine as e

FARM=('農民','綿作農家')

def fill(w):
    for a in w['actors'].values():
        if a['type']=='person':a['alive']=False
    e.begin(w)
    return [a for a in w['actors'].values() if a['type']=='person' and a['origin']=='background_entry' and e.live(a)]

class T(unittest.TestCase):
    def test_mix_and_spread(self):
        w=e.init(42,1000,'summary');self.assertTrue(w['init_v2'])
        n=fill(w);self.assertGreater(len(n),800)
        farm=sum(a['occupation'] in FARM for a in n)/len(n);self.assertGreater(farm,.25)
        south=[a for a in n if a['name'].startswith('南湾')];self.assertGreater(len({a['occupation'] for a in south}),4)
        d=Counter(a['finances']['annual_receipts'] for a in n if a['occupation']=='農民');self.assertGreater(len(d),30)
        self.assertGreater(statistics.pstdev(a['finances']['other_assets'] for a in n),20)
        e.audit(w)
    def test_legacy_flag_and_env(self):
        w=e.init(42,1000,'summary');w.pop('init_v2');n=fill(w)
        self.assertLessEqual(len({a['occupation'] for a in n if a['name'].startswith('南湾')}),3);self.assertLess(sum(a['occupation'] in FARM for a in n),.1*len(n))
        w=e.init(42,1000,'summary');os.environ['CIVCHAT_LEGACY_INIT']='1'
        try:n2=fill(w)
        finally:del os.environ['CIVCHAT_LEGACY_INIT']
        self.assertEqual([a['occupation'] for a in n],[a['occupation'] for a in n2])
if __name__=='__main__':unittest.main()
