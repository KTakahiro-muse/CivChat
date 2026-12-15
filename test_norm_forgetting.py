import os,unittest
import ordinary_innovation as oi

class Api:
    live=staticmethod(lambda a:True)
    def __init__(self):self.events=[]
    def log(self,w,kind,**k):self.events.append(kind)

def world():
    norms={'p':{'first':1},'c1':{'parents':['p','p'],'first':2},'c2':{'parents':['p','p'],'first':3},'c3':{'parents':['p','p'],'first':4}}
    held=lambda *ks:{'life':{'beliefs':{k:{} for k in ks}}}
    return {'ordinary_norms':norms,'actors':{'a':held('p','c1','c2'),'b':held('c2','c3'),'c':held('c2','c3')}}

class Evict(unittest.TestCase):
    def test_evicts_least_held_composite_from_registry_and_beliefs(self):
        w=world();api=Api();oi.evict_composite(w,api)
        self.assertNotIn('c1',w['ordinary_norms']);self.assertIn('p',w['ordinary_norms'])
        self.assertNotIn('c1',w['actors']['a']['life']['beliefs']);self.assertEqual(api.events,['ordinary_norm_forgotten'])
    def test_tie_goes_to_oldest(self):
        w=world();w['actors']['a']['life']['beliefs'].pop('c1');w['actors']['b']['life']['beliefs'].pop('c3');w['actors']['c']['life']['beliefs'].pop('c3')
        w['actors']['a']['life']['beliefs']['c3']={};oi.evict_composite(w,Api())
        self.assertEqual(sorted(w['ordinary_norms']),['c2','c3','p'])
