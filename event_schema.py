"""Compact integer-key event journal; legacy journal remains readable.

The SQL view `events` exposes the original logical columns for hot rows.
Archive-aware readers live in event_journal; cold rows are not in the view.
"""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile

SCHEMA = """
CREATE TABLE IF NOT EXISTS segments(checkpoint TEXT PRIMARY KEY,parent TEXT NOT NULL,
 segment TEXT UNIQUE NOT NULL,first_id INTEGER NOT NULL,last_id INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS segment_names(key INTEGER PRIMARY KEY,name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS kind_names(key INTEGER PRIMARY KEY,name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS event_rows(segment INTEGER NOT NULL,id INTEGER NOT NULL,period INTEGER NOT NULL,
 kind INTEGER NOT NULL,payload BLOB NOT NULL,PRIMARY KEY(segment,id)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS event_rows_kind ON event_rows(kind,period);
CREATE VIEW IF NOT EXISTS events AS SELECT s.name AS segment,e.id,e.period,k.name AS kind,e.payload
 FROM event_rows e JOIN segment_names s ON s.key=e.segment JOIN kind_names k ON k.key=e.kind;
CREATE TABLE IF NOT EXISTS event_blocks(segment INTEGER NOT NULL,first_id INTEGER NOT NULL,last_id INTEGER NOT NULL,
 min_period INTEGER NOT NULL,max_period INTEGER NOT NULL,kinds TEXT NOT NULL,digest TEXT NOT NULL,PRIMARY KEY(segment,first_id)) WITHOUT ROWID;
"""
LEGACY = """
CREATE TABLE IF NOT EXISTS segments(checkpoint TEXT PRIMARY KEY,parent TEXT NOT NULL,
 segment TEXT UNIQUE NOT NULL,first_id INTEGER NOT NULL,last_id INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS events(segment TEXT NOT NULL,id INTEGER NOT NULL,period INTEGER NOT NULL,
 kind TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(segment,id));
CREATE INDEX IF NOT EXISTS event_kind ON events(kind,period);
"""


def compact(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='event_rows'").fetchone() is not None


def initialize(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='events'").fetchone():
        db.executescript(SCHEMA)
    elif compact(db):
        db.executescript(SCHEMA)
    else:
        db.executescript(LEGACY)


class Writer:
    def __init__(self,db):
        self.db=db
        self.v2=compact(db)
        self.segments={}
        self.kinds={}
    def key(self,table,name,cache):
        if name not in cache:
            self.db.execute(f'INSERT OR IGNORE INTO {table}(name) VALUES(?)',(name,))
            cache[name]=self.db.execute(f'SELECT key FROM {table} WHERE name=?',(name,)).fetchone()[0]
        return cache[name]
    def insert(self,rows):
        if not self.v2:
            self.db.executemany('INSERT INTO events VALUES(?,?,?,?,?)',rows)
        else:
            def converted():
                for segment,ident,period,kind,payload in rows:
                    yield (self.key('segment_names',segment,self.segments),ident,period,
                           self.key('kind_names',kind,self.kinds),payload)
            self.db.executemany('INSERT INTO event_rows VALUES(?,?,?,?,?)',converted())


def _hash_rows(db):
    """Exact storage representation of every hot row (including orphans)."""
    h=hashlib.sha256();n=0
    import json
    for seg,ident,period,kind,payload in db.execute('SELECT segment,id,period,kind,payload FROM events ORDER BY segment,id'):
        raw=payload.encode('utf-8') if isinstance(payload,str) else payload
        header=json.dumps([seg,ident,period,kind,isinstance(payload,str),len(raw)],ensure_ascii=False,separators=(',',':')).encode()
        h.update(header);h.update(b'\n');h.update(raw);h.update(b'\n');n+=1
    return n,h.hexdigest()


def migrate(root):
    """Offline, verified atomic replacement of legacy SQLite. No event is removed."""
    path=Path(root)/'events.sqlite'
    if not path.is_file():return dict(events=0,saved_bytes=0)
    if any(path.with_name(path.name+s).exists() for s in ('-wal','-journal','-shm')):
        raise ValueError('event journal must be closed before migration')
    import event_subject_index
    from chunk_storage import sync_dir
    before=path.stat().st_size
    fd,tmp=tempfile.mkstemp(prefix='event-schema-',suffix='.sqlite.tmp',dir=path.parent);os.close(fd)
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(tmp)) as dest:
            if compact(src):return dict(already_compact=True,saved_bytes=0)
            known={'segments','events','event_subject_segments','event_subjects'}
            extra={name for name, in src.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%'")}-known
            if extra:raise ValueError('unknown journal objects; migration refused: '+', '.join(sorted(extra)))
            src.execute('BEGIN')
            dest.executescript(SCHEMA+event_subject_index.SCHEMA)
            dest.execute('BEGIN')
            dest.executemany('INSERT INTO segments VALUES(?,?,?,?,?)',src.execute('SELECT * FROM segments'))
            writer=Writer(dest)
            cursor=src.execute('SELECT segment,id,period,kind,payload FROM events ORDER BY segment,id')
            n=0
            while batch:=cursor.fetchmany(4096):
                writer.insert(batch);n+=len(batch)
            for table,cols in [('event_subject_segments','segment'),('event_subjects','segment,actor,ids')]:
                if src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                    dest.executemany(f'INSERT INTO {table} VALUES('+','.join('?' for _ in cols.split(','))+')',src.execute(f'SELECT {cols} FROM {table}'))
                    if list(src.execute(f'SELECT {cols} FROM {table} ORDER BY {cols}'))!=list(dest.execute(f'SELECT {cols} FROM {table} ORDER BY {cols}')):
                        raise ValueError('subject index migration mismatch')
            dest.commit()
            dest.execute('VACUUM')
            if _hash_rows(src)!=_hash_rows(dest) or dest.execute('PRAGMA integrity_check').fetchone()!=('ok',):
                raise ValueError('event schema migration mismatch')
            if list(src.execute('SELECT * FROM segments ORDER BY checkpoint'))!=list(dest.execute('SELECT * FROM segments ORDER BY checkpoint')):
                raise ValueError('segment migration mismatch')
        with open(tmp,'rb') as f:os.fsync(f.fileno())
        os.replace(tmp,path);sync_dir(path.parent)
        return dict(events=n,old_bytes=before,new_bytes=path.stat().st_size,saved_bytes=before-path.stat().st_size)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
