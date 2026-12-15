"""Compact derived per-segment actor index. Payloads remain authoritative."""
import json
import sqlite3
import zlib
from pathlib import Path
from event_codec import decode

WHO=('actor','peer','payer','payee')
SCHEMA="""
CREATE TABLE IF NOT EXISTS event_subject_segments(segment TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS event_subjects(segment TEXT NOT NULL,actor TEXT NOT NULL,ids BLOB NOT NULL,PRIMARY KEY(segment,actor));
"""


def add(index,event):
    parents=event.get('parents')
    # Legacy non-array parent fields may have different SQL/Python semantics.
    # Leave their segments unindexed and use the original exact scan.
    if parents is not None and not isinstance(parents,list):
        return False
    keys={event.get(k) for k in WHO if isinstance(event.get(k),str)}
    keys.update(x for x in (parents or []) if isinstance(x,str))
    for k in keys:index.setdefault(k,[]).append(event['id'])
    return True


def pack(ids):
    out=bytearray();last=0
    for ident in ids:
        n=ident-last
        if n<=0:raise ValueError('event subject index IDs not increasing')
        last=ident
        while n>=128:
            out.append((n&127)|128);n>>=7
        out.append(n)
    return zlib.compress(out,level=1)


def unpack(data):
    out=[];last=n=shift=0
    for byte in zlib.decompress(data):
        n|=(byte&127)<<shift
        if byte&128:
            shift+=7
            if shift>70:raise ValueError('invalid event subject index')
        else:
            if n<=0:raise ValueError('invalid event subject index')
            last+=n;out.append(last);n=shift=0
    if shift:raise ValueError('truncated event subject index')
    return out


def publish(db,segment,index):
    db.executemany('INSERT INTO event_subjects VALUES(?,?,?)',
                   ((segment,k,pack(ids)) for k,ids in sorted(index.items())))
    db.execute('INSERT INTO event_subject_segments VALUES(?)',(segment,))


def exists(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='event_subject_segments'").fetchone() is not None


def rows(db,segment,actor,period=None,root=None):
    """None means this legacy segment requires a full scan; [] is authoritative."""
    if db.execute('SELECT 1 FROM event_subject_segments WHERE segment=?',(segment,)).fetchone() is None:
        return None
    row=db.execute('SELECT ids FROM event_subjects WHERE segment=? AND actor=?',(segment,actor)).fetchone()
    if row is None:return []
    ids=unpack(row[0]);out=[]
    if root is not None:
        import event_archive
        cold=event_archive.rows(root,db,segment,ids=ids)
        if cold is not None:
            if len(cold)!=len(ids):raise ValueError('event subject index refers to absent payload')
            return [json.loads(x[3]) for x in cold if period is None or x[1]<=period]
    for i in range(0,len(ids),500):
        batch=ids[i:i+500]
        q='SELECT payload FROM events WHERE segment=? AND id IN ('+','.join('?' for _ in batch)+') ORDER BY id'
        found=[json.loads(decode(x[0])) for x in db.execute(q,[segment,*batch])]
        if len(found)!=len(batch):raise ValueError('event subject index refers to absent payload')
        out.extend(x for x in found if period is None or x['period']<=period)
    return out


def build(root):
    """Offline, derived metadata only; publish each completed segment atomically."""
    from event_journal import lineage
    root=Path(root)
    path=root/'events.sqlite'
    if not path.is_file():return dict(segments=0,events=0,subjects=0,skipped=0)
    result=dict(segments=0,events=0,subjects=0,skipped=0)
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA)
        chain,_=lineage(db,(root/'LATEST').read_text().strip())
        for _,segment,_,_ in chain:
            if db.execute('SELECT 1 FROM event_subject_segments WHERE segment=?',(segment,)).fetchone():continue
            index={};ok=True;count=0
            import event_archive
            cold=event_archive.rows(root,db,segment)
            source=((x[3],) for x in cold) if cold is not None else db.execute('SELECT payload FROM events WHERE segment=? ORDER BY id',(segment,))
            for payload, in source:
                count+=1
                if not add(index,json.loads(decode(payload))):ok=False;break
            if not ok:
                result['skipped']+=1;continue
            publish(db,segment,index);db.commit()
            result['segments']+=1;result['events']+=count;result['subjects']+=len(index)
    return result
