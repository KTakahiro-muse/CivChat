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


class PackTests(unittest.TestCase):
    def _store(self,temp):
        root=Path(temp)/'source';root.mkdir()
        a=root/'season-000001-a';a.mkdir();b=root/'season-000002-b';b.mkdir()
        rows=[{'id':i,'content':hashlib.sha256(str(i).encode()).hexdigest()} for i in range(4000)]
        raw=json.dumps(rows,separators=(',',':')).encode()
        raw2=json.dumps([{'id':-1,'content':'new'},*rows],separators=(',',':')).encode()
        cs.write(a/'world.json',raw);cs.write(b/'world.json',raw2)
        return root,a,b,raw,raw2

    def test_pack_roundtrip_digest_and_mixed_hot_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            root,a,b,raw,raw2=self._store(temp)
            import storage_profile
            before={'world':storage_profile.logical_digest(json.loads(raw2))}
            loose_before=sum(1 for p in (root/'chunks').iterdir() if p.is_file())
            self.assertGreater(loose_before,2)
            result=cs.pack_loose(root,max_pack_bytes=64*1024)
            self.assertEqual(result['loose_remaining'],0)
            self.assertGreaterEqual(result['packs'],2)  # cap forces several packs
            files_after=sum(1 for p in (root/'chunks').rglob('*') if p.is_file())
            self.assertLess(files_after,loose_before)
            # Logical content and digest are identical after packing.
            self.assertEqual(cs.read(a/'world.json'),raw)
            self.assertEqual(cs.read(b/'world.json'),raw2)
            self.assertEqual(storage_profile.logical_digest(json.loads(cs.read(b/'world.json'))),before['world'])
            self.assertEqual(cs.migrate_packs(root,dry_run=True)['blobs'],0)
            # Hot path still writes loose; mixed packed+loose store reads back.
            c=root/'season-000003-c';c.mkdir()
            raw3=json.dumps([{'id':-2,'content':'hot'}],separators=(',',':')).encode()
            cs.write(c/'world.json',raw3,previous=b/'world.json')
            self.assertEqual(cs.read(c/'world.json'),raw3)
            self.assertEqual(cs.read(b/'world.json'),raw2)

    def test_fork_from_packed_store_is_self_contained_and_shared(self):
        with tempfile.TemporaryDirectory() as temp:
            root,a,b,raw,raw2=self._store(temp)
            cs.pack_loose(root)
            dest=Path(temp)/'branch';dest.mkdir()
            shutil.copytree(b,dest/b.name)
            cs.fork_chunks(root,dest,b.name)
            # Pack-granularity sharing: the dest pack is the same inode.
            src_pack=next((root/'chunks'/'packs').iterdir())
            self.assertTrue(os.path.samefile(src_pack,dest/'chunks'/'packs'/src_pack.name))
            self.assertEqual(cs.referenced_keys(root,b.name),cs.referenced_keys(dest,b.name))
            shutil.rmtree(root)
            self.assertEqual(old.read_bytes(dest/b.name/'world.json'),raw2)

    def test_failed_pack_publishes_no_index_and_keeps_loose(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'source';root.mkdir()
            pool=root/'chunks';pool.mkdir()
            # A loose blob whose content does not hash to its name:
            # sealing it must fail verification.
            key=hashlib.sha256(b'expected raw').hexdigest()
            (pool/key).write_bytes(gzip.compress(b'other raw'))
            with self.assertRaisesRegex(ValueError,'pack verification failed'):
                cs.pack_loose(root)
            # The index must not point at the unverified pack, and the
            # loose file must still be there and readable.
            self.assertNotIn(key,cs.pack_index(root))
            self.assertTrue((pool/key).is_file())
            self.assertEqual(cs.blob_bytes(root,key),gzip.compress(b'other raw'))

    def test_pack_replaces_corrupt_same_size_pack_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root,a,b,raw,raw2=self._store(temp)
            pool=root/'chunks'
            loose=sorted(p.name for p in pool.iterdir()
                         if p.is_file() and cs.HASH.fullmatch(p.name))
            # Reproduce pack_loose's grouping for the default cap: one
            # group, pack id from the concatenated sorted keys, payload
            # from the loose bytes in the same order.
            payload=b''.join((pool/k).read_bytes() for k in loose)
            pack_id=hashlib.sha256(''.join(loose).encode()).hexdigest()
            packs=pool/'packs';packs.mkdir()
            corrupt=packs/(pack_id+'.pack')
            corrupt.write_bytes(b'\x00'*len(payload))
            result=cs.pack_loose(root)
            self.assertGreater(result['blobs'],0)
            self.assertEqual(corrupt.read_bytes(),payload)
            self.assertEqual(cs.read(a/'world.json'),raw)
            self.assertEqual(cs.read(b/'world.json'),raw2)

    def test_orphan_pack_is_ignored_and_reclaimed(self):
        with tempfile.TemporaryDirectory() as temp:
            root,a,b,raw,raw2=self._store(temp)
            cs.pack_loose(root)
            orphan=root/'chunks'/'packs'/('0'*64+'.pack')
            orphan.write_bytes(b'never published')
            self.assertEqual(cs.read(b/'world.json'),raw2)  # no index entry -> ignored
            self.assertEqual(cs.reclaim_orphans(root),1)
            self.assertFalse(orphan.exists())
            self.assertEqual(cs.read(b/'world.json'),raw2)


    def _packed_key(self, root, b):
        index = cs.pack_index(root)
        return sorted(index)[0]

    def _write_index(self, root, entries):
        cs._index_cache.clear()
        (root/'chunks'/'pack_index.json').write_text(json.dumps(dict(version=1, entries=entries)))

    def test_blob_exists_is_false_when_pack_file_is_missing(self):
        # Review 89: an index entry alone must not count as existence.
        with tempfile.TemporaryDirectory() as temp:
            root,a,b,raw,raw2=self._store(temp)
            cs.pack_loose(root)
            key=self._packed_key(root,b)
            self.assertTrue(cs.blob_exists(root,key))
            for pack in (root/'chunks'/'packs').iterdir():
                pack.chmod(0o644); pack.unlink()
            self.assertFalse(cs.blob_exists(root,key))
            # The previous-checkpoint reuse in write() must not publish a
            # new checkpoint over missing chunks: it re-stores them loose.
            c=root/'season-000003-c';c.mkdir()
            cs.write(c/'world.json',raw2,previous=b/'world.json')
            self.assertEqual(cs.read(c/'world.json'),raw2)

    def test_blob_bytes_falls_back_to_loose_when_pack_is_missing(self):
        # Review 90: a surviving loose copy is used when the pack cannot
        # be read, instead of failing outright.
        with tempfile.TemporaryDirectory() as temp:
            root,a,b,raw,raw2=self._store(temp)
            cs.pack_loose(root)
            key=self._packed_key(root,b)
            compressed=cs.blob_bytes(root,key)
            saved={k:cs.blob_bytes(root,k) for k in cs.manifest(b/'world.json')['chunks']}
            for pack in (root/'chunks'/'packs').iterdir():
                pack.chmod(0o644); pack.unlink()
            for k,data in saved.items():
                loose=cs.blob(root,k); loose.write_bytes(data); loose.chmod(0o444)
            self.assertEqual(cs.blob_bytes(root,key),compressed)
            self.assertEqual(cs.read(b/'world.json'),raw2)

    def test_blob_bytes_falls_back_to_loose_when_pack_is_truncated(self):
        with tempfile.TemporaryDirectory() as temp:
            root,a,b,raw,raw2=self._store(temp)
            cs.pack_loose(root)
            key=self._packed_key(root,b)
            compressed=cs.blob_bytes(root,key)
            pack_id=cs.pack_index(root)[key][0]
            pack=root/'chunks'/'packs'/(pack_id+'.pack')
            pack.chmod(0o644); pack.write_bytes(pack.read_bytes()[:1])
            loose=cs.blob(root,key); loose.write_bytes(compressed); loose.chmod(0o444)
            self.assertEqual(cs.blob_bytes(root,key),compressed)

    def test_decompress_chunk_enforces_limit_during_expansion(self):
        # Review 174: the size limit applies while decompressing, not
        # only after the whole payload has been expanded.
        self.assertEqual(cs.decompress_chunk(gzip.compress(b'x'*cs.MAX)), b'x'*cs.MAX)
        with self.assertRaises(ValueError):
            cs.decompress_chunk(gzip.compress(b'x'*(cs.MAX+1)))
        with self.assertRaises(ValueError):
            cs.decompress_chunk(gzip.compress(b'0'*(64*1024*1024)))
        # And through the public read path.
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'source';root.mkdir()
            a=root/'season-000001-a';a.mkdir()
            big=b'y'*(cs.MAX+1); key=cs.sha(big)
            blob=cs.blob(root,key); blob.parent.mkdir(exist_ok=True)
            blob.write_bytes(gzip.compress(big))
            info=dict(version=1,bytes=len(big),sha256=cs.sha(big),chunks=[key])
            cs.reference(a/'world.json').write_text(json.dumps(info))
            with self.assertRaises(ValueError):
                cs.read(a/'world.json')

    def test_pack_index_rejects_pack_id_outside_pack_directory(self):
        # Review 175: a pack id is a content hash; traversal values are
        # rejected when the index is loaded, before any path is built.
        with tempfile.TemporaryDirectory() as temp:
            root,a,b,raw,raw2=self._store(temp)
            cs.pack_loose(root)
            key=self._packed_key(root,b)
            entry=list(cs.pack_index(root)[key])
            for bad in ('../../secret','..','not-a-hash',''):
                entry[0]=bad
                self._write_index(root,{key:entry})
                with self.assertRaises(ValueError, msg=bad):
                    cs.pack_index(root)
            cs._index_cache.clear()

    def test_pack_index_rejects_oversized_entry_length(self):
        # Review 176 (the part that held): the read length named by an
        # index entry has an upper bound.
        with tempfile.TemporaryDirectory() as temp:
            root,a,b,raw,raw2=self._store(temp)
            cs.pack_loose(root)
            key=self._packed_key(root,b)
            entry=list(cs.pack_index(root)[key]); entry[2]=cs.MAX_BLOB+1
            self._write_index(root,{key:entry})
            with self.assertRaises(ValueError):
                cs.pack_index(root)
            cs._index_cache.clear()

    def test_blob_bytes_rejects_entry_range_beyond_pack_file(self):
        # Review 176: an offset/length pair pointing past the end of the
        # pack file is an error, not a short or silent read.
        with tempfile.TemporaryDirectory() as temp:
            root,a,b,raw,raw2=self._store(temp)
            cs.pack_loose(root)
            key=self._packed_key(root,b)
            entry=list(cs.pack_index(root)[key]); entry[1]=10**9
            self._write_index(root,{key:entry})
            with self.assertRaises(ValueError):
                cs.blob_bytes(root,key)
            cs._index_cache.clear()

if __name__=='__main__':
    unittest.main()
