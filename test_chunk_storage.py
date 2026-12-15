import gzip
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import chunk_storage as cs
import checkpoint_storage as old
import adaptive
import event_codec
import event_journal
import life_timeline
import sqlite3


class ChunkTests(unittest.TestCase):
    def test_dedup_insertion_and_independent_fork(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'source';root.mkdir()
            dest=Path(temp)/'branch';dest.mkdir()
            a=root/'season-000001-a';a.mkdir()
            b=root/'season-000002-b';b.mkdir()
            rows=[{'id':i,'content':hashlib.sha256(str(i).encode()).hexdigest()} for i in range(20000)]
            raw=json.dumps(rows,separators=(',',':')).encode()
            first=cs.write(a/'world.json',raw)
            second_raw=json.dumps([{'id':-1,'content':'new'},*rows],separators=(',',':')).encode()
            second=cs.write(b/'world.json',second_raw)
            self.assertGreater(len(set(first['chunks'])&set(second['chunks'])),len(first['chunks'])//2)
            self.assertEqual(old.read_bytes(b/'world.json'),second_raw)
            shutil.copytree(b,dest/b.name)
            cs.fork_chunks(root,dest,b.name)
            key=second['chunks'][-1]
            self.assertTrue(os.path.samefile(cs.blob(root,key),cs.blob(dest,key)))
            shutil.rmtree(root)
            self.assertEqual(old.read_bytes(dest/b.name/'world.json'),second_raw)

    def test_migrate_origin_and_legacy_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            r=Path(temp);f=r/'season-000001-a';f.mkdir()
            (r/'LATEST').write_text(f.name)
            q={'id':'q','period':1,'view':{'name':'人物'}}
            raw=json.dumps({'period':1,'requests':[q]}).encode()
            digest=cs.sha(raw)
            origin=r/'origins'/digest;origin.mkdir(parents=True)
            gz=origin/'world.json.gz';gz.write_bytes(gzip.compress(raw))
            manifest={'sha256':digest,'requests':['q'],'files':{'world.json.gz':cs.sha(gz.read_bytes())}}
            (origin/'manifest.json').write_text(json.dumps(manifest))
            self.assertEqual(cs.migrate(r)['files'],1)
            self.assertFalse(gz.exists())
            self.assertEqual(adaptive.origin(r,dict(q,origin_snapshot=digest),True)['period'],1)
            self.assertEqual(cs.migrate(r)['files'],0)
            blob=cs.blob(r,cs.manifest(origin/'world.json')['chunks'][0])
            blob.chmod(0o644);blob.write_bytes(gzip.compress(b'corrupt'))
            with self.assertRaises(ValueError):
                adaptive.origin(r,dict(q,origin_snapshot=digest),True)

    def test_capture_origin_new_format(self):
        with tempfile.TemporaryDirectory() as temp:
            r=Path(temp);q={'id':'q','period':1,'view':{}}
            w={'period':1,'requests':[q]}
            adaptive.capture(r,w,None,[q])
            self.assertEqual(adaptive.origin(r,q,True)['period'],1)

    def test_event_codec_and_migration(self):
        with tempfile.TemporaryDirectory() as temp:
            r=Path(temp);(r/'LATEST').write_text('one')
            payload=json.dumps(dict(id=1,period=1,kind='life_choice',actor='A',parents=['B'],detail='漢字'*300),ensure_ascii=False)
            self.assertEqual(event_codec.decode(event_codec.encode(payload)),payload)
            with sqlite3.connect(r/'events.sqlite') as db:
                db.executescript('CREATE TABLE segments(checkpoint TEXT,parent TEXT,segment TEXT,first_id INTEGER,last_id INTEGER); CREATE TABLE events(segment TEXT,id INTEGER,period INTEGER,kind TEXT,payload TEXT);')
                db.execute("INSERT INTO segments VALUES ('one','','g',1,1)")
                db.execute("INSERT INTO events VALUES ('g',1,1,'life_choice',?)",(payload,))
            before=life_timeline.rows(r,'B')
            result=event_codec.migrate(r)
            self.assertEqual(result['compressed_rows'],1)
            self.assertEqual(before,life_timeline.rows(r,'B'))
            self.assertEqual(event_journal.query(r)['events'],before)
            self.assertEqual(event_codec.migrate(r)['compressed_rows'],0)


if __name__=='__main__':
    unittest.main()
