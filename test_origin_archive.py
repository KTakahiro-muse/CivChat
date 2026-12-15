import copy
import gzip
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

import adaptive
import chunk_storage as cs
import origin_archive as oa
import run


class OriginArchiveTests(unittest.TestCase):
    def make(self,root,period=4,version=2):
        q=dict(id=f'{period}:A',period=period,view={'name':'甲','amount':2**130})
        w={'period':period,'requests':[q],'emotion_records':{'A':[{'emotion':'喜び','text':'x'*400000}]},'other':{'b':1,'a':-0.0}}
        expected=copy.deepcopy(w)
        oa.configure(root,version)
        adaptive.capture(root,w,None,[q])
        return q,expected

    def test_mixed_versions_full_and_projection(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp)
            q1,w1=self.make(r,1,1)
            q2,w2=self.make(r,4,2)
            self.assertEqual(adaptive.origin(r,q1,True),w1)
            self.assertEqual(oa.encode(adaptive.origin(r,q2,True)),oa.encode(w2))
            adaptive.verify_origins(r,[q1,q2])
            with self.assertRaises(ValueError):
                adaptive.verify_origins(r,[dict(q2,view={'name':'incorrect'})])
            d=r/'origins'/q2['origin_snapshot']
            info=oa.manifest(d,q2['origin_snapshot'])
            self.assertEqual([f[0] for f in info['fields']],list(w2))
            self.assertEqual(info['requests'],[q2['id']])

    def test_projection_vs_full_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);q,w=self.make(r);d=r/'origins'/q['origin_snapshot']
            info=oa.manifest(d,q['origin_snapshot'])
            k=next(f[2][0] for f in info['fields'] if f[0]=='emotion_records')
            blob=cs.blob(r,k);blob.chmod(0o644);blob.write_bytes(gzip.compress(b'corrupt'))
            # Explicitly document partial verification's detection boundary.
            adaptive.verify_origins(r,[q])
            with self.assertRaises(ValueError):adaptive.origin(r,q,True)
            k=next(f[2][0] for f in info['fields'] if f[0]=='requests')
            cs.blob(r,k).unlink()
            with self.assertRaises(FileNotFoundError):adaptive.verify_origins(r,[q])

    def test_resident_projection_reuse_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);q,w=self.make(r);cache={}
            adaptive.verify_origins(r,[q],verified=cache)
            self.assertTrue(cache)
            with patch('origin_archive.gzip.decompress',side_effect=AssertionError('redundant decompression')):
                adaptive.verify_origins(r,[q],verified=cache)
            d=r/'origins'/q['origin_snapshot']
            k=next(f[2][0] for f in oa.manifest(d,q['origin_snapshot'])['fields'] if f[0]=='requests')
            blob=cs.blob(r,k);blob.chmod(0o644);blob.write_bytes(gzip.compress(b'corrupt'))
            with self.assertRaises(ValueError):adaptive.verify_origins(r,[q],verified=cache)

    def test_manifest_tampering_and_downgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);q,w=self.make(r);d=r/'origins'/q['origin_snapshot']
            path=d/oa.FILE;raw=path.read_bytes();info=json.loads(raw)
            info['fields'].reverse();path.write_bytes(oa.encode(info))
            with self.assertRaises(ValueError):adaptive.verify_origins(r,[q])
            path.write_bytes(raw)
            meta=d/'manifest.json';row=json.loads(meta.read_bytes());row['origin_format']=1;meta.write_bytes(oa.encode(row))
            with self.assertRaises(ValueError):adaptive.verify_origins(r,[q])

    def test_fork_references_and_independent_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source';source.mkdir();dest=Path(tmp)/'dest'
            q1,w1=self.make(source,1,1);q2,w2=self.make(source,4,2)
            checkpoint='season-000004-a';(source/checkpoint).mkdir()
            (source/'LATEST').write_text(checkpoint)
            (source/'evolution_rules').mkdir()
            run.fork(source,dest)
            self.assertEqual(oa.format_for(dest),2)
            shutil.rmtree(source)
            adaptive.verify_origins(dest,[q1,q2])
            self.assertEqual(adaptive.origin(dest,q2,True),w2)

    def test_interrupted_capture_and_unknown_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);oa.configure(r,2)
            q={'id':'4:A','period':4,'view':{}}
            w={'period':4,'requests':[q]}
            physics=Mock();physics.export.side_effect=OSError('interrupted export')
            with self.assertRaises(OSError):adaptive.capture(r,w,physics,[q])
            self.assertNotIn('origin_snapshot',q)
            self.assertEqual(list((r/'origins').iterdir()),[])
            adaptive.capture(r,w,None,[q])
            adaptive.verify_origins(r,[q])
            (r/oa.POLICY).write_text('{"version":3}')
            with self.assertRaises(ValueError):adaptive.capture(r,w,None,[q])

    def test_unchanged_fields_reuse_and_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);q,w=self.make(r)
            first=oa.manifest(r/'origins'/q['origin_snapshot'],q['origin_snapshot'])
            changed=copy.deepcopy(w);changed['period']=5;changed['requests'][0]['period']=5
            newq=changed['requests'][0]
            adaptive.capture(r,changed,None,[newq])
            second=oa.manifest(r/'origins'/newq['origin_snapshot'],newq['origin_snapshot'])
            firstfields={f[0]:f[2] for f in first['fields']}
            secondfields={f[0]:f[2] for f in second['fields']}
            self.assertEqual(firstfields['emotion_records'],secondfields['emotion_records'])
            self.assertNotEqual(firstfields['period'],secondfields['period'])
            changed['emotion_records']['A'][0]['emotion']='悲しみ'
            last=oa.store(r,changed,[newq['id']])
            self.assertNotEqual(secondfields['emotion_records'],next(f[2] for f in last['fields'] if f[0]=='emotion_records'))


if __name__=='__main__':
    unittest.main()
