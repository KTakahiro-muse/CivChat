"""Versioned lossless SQLite event payloads; legacy TEXT remains readable."""
from contextlib import closing
import hashlib
import json
import os
import sqlite3
import tempfile
import zlib
from pathlib import Path

MAGIC=b'CZE1'
# Stable schema vocabulary, not a learned dictionary of any particular run.
# Never alter this dictionary for version 1.
DICTIONARY=(
    b'{"id":,"period":,"kind":"payment","payer":"BACKGROUND","payee":"N0000",'
    b'"cents":,"reason":,"actor":"N0000","peer":"N0000","activity":"production",'
    b'"hours":,"attempts":,"successes":,"p":,"ps":,"kind":"activity",'
    b'"kind":"exchange","mode":,"accepted":true,"relation":"acquaintance",'
    b'"directory":false,"first":true,"origin":,"kind":"institution_knowledge",'
    b'"institution":"ordinary:","object":"O0000000","kind":"life_relationship",'
    b'"contacts":,"kind":"life_choice","goal":"curiosity","success":true,'
    b'"previous_goal":null,"baseline":,"decision_scores":{"security":,"belonging":,'
    b'"curiosity":,"expression":,"rest":},"needs_before":,"needs_after":,'
    b'"kind":"institution_practice","practice":"social","kind":"background_wage_settled",'
    b'"kind":"institution_join","kind":"institution_leave","kind":"use_object",'
    b'"kind":"culture_reinforcement","kind":"create_object","kind":"phenomenon_spread",'
    b'"kind":"sale","kind":"criterion_adopted","kind":"phenomenon_interaction",'
    b'"kind":"tell","parents":[],"source":,"target":,"value":,"amount":,'
    b'"kind":"payment","payer":,"payee":,"cents":,"reason":,"actor":,"peer":,'
    b'{"id":,"period":,"kind":'
)


def encode(text):
    raw=text.encode('utf-8')
    if len(raw)<64:
        return text
    compressor=zlib.compressobj(level=1,zdict=DICTIONARY)
    data=MAGIC+compressor.compress(raw)+compressor.flush()
    return data if len(data)+8<len(raw) else text


def decode(payload):
    if isinstance(payload,str):
        return payload
    if not isinstance(payload,bytes) or not payload.startswith(MAGIC):
        raise ValueError('unknown event payload encoding')
    d=zlib.decompressobj(zdict=DICTIONARY)
    raw=d.decompress(payload[len(MAGIC):])+d.flush()
    if not d.eof or d.unused_data:
        raise ValueError('invalid event payload')
    return raw.decode('utf-8')


def _logical_digest(db):
    digest=hashlib.sha256()
    count=0
    # Row order is stable even while payloads are replaced. Include metadata.
    for segment,ident,period,kind,payload in db.execute('SELECT segment,id,period,kind,payload FROM events ORDER BY segment,id'):
        digest.update(json.dumps([segment,ident,period,kind,decode(payload)],ensure_ascii=False,separators=(',',':')).encode())
        digest.update(b'\n')
        count+=1
    segments=list(db.execute('SELECT * FROM segments ORDER BY checkpoint'))
    return count,digest.hexdigest(),segments


def migrate(root):
    """Offline copy/transform/verify/replace; leave original untouched on error."""
    path=Path(root)/'events.sqlite'
    if not path.is_file():
        return dict(events=0,saved_bytes=0)
    # Do not risk discarding outstanding WAL or rollback state.
    if any(path.with_name(path.name+s).exists() for s in ('-wal','-journal','-shm')):
        raise ValueError('event journal must be closed before migration')
    from chunk_storage import sync_dir
    before=path.stat().st_size
    fd,tmp=tempfile.mkstemp(prefix='events.',suffix='.sqlite.tmp',dir=path.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as source, closing(sqlite3.connect(tmp)) as target:
            source.backup(target)
            import event_schema
            changed=0
            if event_schema.compact(target):
                # The compact table deliberately has no rowid. Cold archive
                # payloads are already compressed independently and untouched.
                last=(-1,-1)
                while True:
                    rows=target.execute('SELECT segment,id,payload FROM event_rows WHERE (segment,id)>(?,?) ORDER BY segment,id LIMIT 4096',last).fetchall()
                    if not rows:break
                    updates=[]
                    for seg,ident,payload in rows:
                        if isinstance(payload,str):
                            encoded=encode(payload)
                            if isinstance(encoded,bytes):updates.append((encoded,seg,ident))
                    target.executemany('UPDATE event_rows SET payload=? WHERE segment=? AND id=?',updates)
                    target.commit();changed+=len(updates);last=rows[-1][:2]
            else:
                # Batch by rowid to avoid retaining all payloads in memory.
                last=0
                while True:
                    rows=target.execute('SELECT rowid,payload FROM events WHERE rowid>? ORDER BY rowid LIMIT 4096',(last,)).fetchall()
                    if not rows:break
                    updates=[]
                    for rid,payload in rows:
                        if isinstance(payload,str):
                            encoded=encode(payload)
                            if isinstance(encoded,bytes):updates.append((encoded,rid))
                    target.executemany('UPDATE events SET payload=? WHERE rowid=?',updates)
                    target.commit();changed+=len(updates);last=rows[-1][0]
            target.execute('VACUUM')
            expected=_logical_digest(source)
            if _logical_digest(target)!=expected or target.execute('PRAGMA integrity_check').fetchone()!=('ok',):
                raise ValueError('event journal migration checksum mismatch')
        with open(tmp,'rb') as f:
            os.fsync(f.fileno())
        os.replace(tmp,path)
        sync_dir(path.parent)
        return dict(events=expected[0],compressed_rows=changed,old_bytes=before,
                    new_bytes=path.stat().st_size,saved_bytes=before-path.stat().st_size)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
