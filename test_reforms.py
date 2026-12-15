import unittest
from unittest.mock import patch
import reforms as rf,engine as e
class Reforms(unittest.TestCase):
 def test_recipe(self):
  rule=lambda n:{'ops':[{'op':'produce','kind':'equipment','units':n}]}
  self.assertGreater(rf.recipe(rule(3))[0],rf.recipe(rule(1))[0])
  self.assertGreater(rf.recipe(rule(3))[1],rf.recipe(rule(1))[1])
 def test_function(self):
  actor={'occupation':'A','skills':{'work':.8}}
  proposal={'ops':[{'op':'produce','kind':'equipment','units':1}],'function':{'effect':'equipment','target':'work'}}
  rf.validate(proposal,actor)
  obj={'function':{**proposal['function'],'scope':'A'}}
  self.assertTrue(rf.compatible(obj,actor,'work'))
  self.assertFalse(rf.compatible(obj,actor,'research'))
  self.assertFalse(rf.compatible(obj,{'occupation':'B'},'work'))
  proposal['function']['target']='learn'
  with self.assertRaises(ValueError):rf.validate(proposal,actor)
 def test_willingness(self):
  a={'occupation':'A','arrears':0,'finances':{'annual_expenses':100},'known_objects':[],'preferences':{'work':.8}}
  w={'actors':{'a':a},'money':{'a':10000},'objects':{}}
  o={'kind':'equipment','topic':'test','function':{'effect':'equipment','target':'work','scope':'B'}}
  self.assertEqual(rf.willingness(w,'a',o),0)
  o['function']['scope']='A'
  self.assertGreater(rf.willingness(w,'a',o),0)
  a['arrears']=1
  self.assertEqual(rf.willingness(w,'a',o),0)
