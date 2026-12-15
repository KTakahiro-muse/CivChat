import unittest,tempfile
from pathlib import Path
from unittest.mock import patch,Mock
import play,engine as e,evolution as evo
class V49(unittest.TestCase):
 def test_random_genius_even_broke(self):
  w=e.init(42,44);w['actors']['01'].update(genius=True,arrears=999999);w['money']['01']=0
  self.assertTrue(evo.draw(w,'01',lambda *args:Mock(random=lambda:.1)))
  self.assertFalse(evo.draw(w,'01',lambda *args:Mock(random=lambda:.9)))
  w['actors']['01']['genius']=False
  self.assertTrue(evo.draw(w,'01',lambda *args:Mock(random=lambda:.001)))
 def test_unrestricted_and_executable(self):
  w,p=play.read(Path('run'))
  if w is None or w['period']!=16:self.skipTest('requires year4 checkpoint')
  p=play.advance(w,p,None,'host');r=w['request'];rid=r['subject']['id']
  play.resolve(w,dict(batch=r['batch'],innovation=dict(name='意味のない独自挨拶',idea='職場で毎季一度だけ逆さに挨拶する。',circumstances='日常の職場で思いついた。')))
  self.assertEqual(evo.outstanding(w),[rid])
  while w['request']:play.resolve(w,dict(batch=w['request']['batch'],defer='test only'))
  with self.assertRaises(ValueError):play.advance(w,p,None,'host')
  with tempfile.TemporaryDirectory() as tmp,patch.object(evo,'ROOT',Path(tmp)):
   path=evo.path_for(rid)
   path.write_text('def self_test():return True\ndef on_start(w,p,record,state,api,actor):\n state["attempted"]=state.get("attempted",0)+1\n api.log(w,"test_greeting",actor=record["actor"])\n')
   evo.install(w,rid)
   self.assertEqual(evo.outstanding(w),[])
   p=play.advance(w,p,None,'host')
   self.assertEqual(w['event_counts']['test_greeting'],1)
   self.assertEqual(w['innovations'][0]['state']['attempted'],1)
   e.audit(w,p)
   path.write_text(path.read_text()+'\n# altered')
   with self.assertRaises(ValueError):evo.verify(w)
