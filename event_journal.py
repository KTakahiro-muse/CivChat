"""Append-only SQLite event journal. Checkpoint ancestry defines committed history.
Before v5.8 discarded events cannot be recovered. Orphan segments are retained
but not visible from LATEST if checkpoint publication was interrupted.
"""
import sqlite3,json,uuid,os,queue,threading
from pathlib import Path
from event_codec import encode,decode
import event_subject_index as subject_index

class Capture:
    def __init__(self,root,w,api):
        self.root=Path(root);self.api=api
        self.parent=(self.root/'LATEST').read_text().strip() if (self.root/'LATEST').exists() else ''
        self.start=w['event_seq'];self.next=self.start+1
        self.segment=uuid.uuid4().hex;self.rows=[];self.committed=False
        self.subjects={};self.subjects_ok=True
        self.encode=json.JSONEncoder(ensure_ascii=False,separators=(',',':')).encode
        self.db=sqlite3.connect(self.root/'events.sqlite')
        self.db.executescript("""PRAGMA journal_mode=DELETE;
        CREATE TABLE IF NOT EXISTS segments(checkpoint TEXT PRIMARY KEY,parent TEXT NOT NULL,
          segment TEXT UNIQUE NOT NULL,first_id INTEGER NOT NULL,last_id INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS events(segment TEXT NOT NULL,id INTEGER NOT NULL,period INTEGER NOT NULL,
          kind TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(segment,id));
        CREATE INDEX IF NOT EXISTS event_kind ON events(kind,period);
        """)
        self.db.executescript(subject_index.SCHEMA)
        # Read immutable checkpoint ancestry before the writer can hold an exclusive lock.
        self.parent_rows,_=lineage(self.db,self.parent)
        self.background=os.environ.get('CIVCHAT_ASYNC_JOURNAL','0')=='1'
        self.worker=None;self.failure=None
        if self.background:
            self.jobs=queue.Queue(maxsize=4)
        else:self.db.execute('BEGIN')
    def _write(self):
        # The worker alone owns its SQLite connection and transaction.
        try:
            with sqlite3.connect(self.root/'events.sqlite') as db:
                db.execute('BEGIN')
                while True:
                    op,data=self.jobs.get()
                    if op=='rows':db.executemany('INSERT INTO events VALUES(?,?,?,?,?)',data)
                    elif op=='index':subject_index.publish(db,self.segment,data)
                    elif op=='publish':
                        db.execute('INSERT INTO segments VALUES(?,?,?,?,?)',data)
                        db.commit();return
                    else:
                        db.rollback();return
        except BaseException as exc:self.failure=exc
        finally:
            if 'db' in locals():db.close()
    def _check(self):
        if self.failure is not None:raise RuntimeError('event journal worker failed') from self.failure
    def _send(self,op,data=None):
        while True:
            self._check()
            if not self.worker.is_alive():raise RuntimeError('event journal worker stopped')
            try:self.jobs.put((op,data),timeout=.1);return
            except queue.Full:continue
    def add(self,e):
        if e['id']!=self.next:raise ValueError('event journal sequence gap')
        self.next+=1
        if self.subjects_ok and not subject_index.add(self.subjects,e):
            self.subjects_ok=False;self.subjects.clear()
        self.rows.append((self.segment,e['id'],e['period'],e['kind'],encode(self.encode(e))))
        if len(self.rows)>=4096:self.flush()
    def flush(self):
        if not self.rows:return
        if self.background:
            self._send('rows',self.rows);self.rows=[]
        else:
            self.db.executemany('INSERT INTO events VALUES(?,?,?,?,?)',self.rows);self.rows.clear()
    def compact(self,w):
        rows=self.parent_rows
        first=rows[0][2] if rows else self.start+1
        if rows and rows[-1][3]!=self.start:raise ValueError('journal checkpoint mismatch')
        keep=[];count=0
        for e in w['events']:
            if first<=e['id']<=w['event_seq'] and e['period']<w['period']:count+=1
            else:keep.append(e)
        if count:
            w['events']=keep
            old=w.get('event_archive',{})
            w['event_archive']=dict(first_id=min(old.get('first_id',first),first),last_id=w['event_seq'],removed=old.get('removed',0)+count)
        elif 'event_archive' in w:w['event_archive']['last_id']=w['event_seq']
    def publish(self,checkpoint,w):
        if self.next!=w['event_seq']+1:raise ValueError('event journal lost events')
        self.flush()
        row=(checkpoint,self.parent,self.segment,self.start+1,w['event_seq'])
        if self.background:
            if self.subjects_ok:self._send('index',self.subjects)
            self._send('publish',row);self.worker.join();self._check()
        else:
            if self.subjects_ok:subject_index.publish(self.db,self.segment,self.subjects)
            self.db.execute('INSERT INTO segments VALUES(?,?,?,?,?)',row)
            self.db.commit()
        self.committed=True
    def __enter__(self):
        if getattr(self.api,'EVENT_SINK',None) is not None:raise ValueError('nested event capture')
        if self.background:
            self.worker=threading.Thread(target=self._write,name='civchat-journal',daemon=True)
            self.worker.start()
        self.api.EVENT_SINK=self.add;return self
    def __exit__(self,*args):
        self.api.EVENT_SINK=None
        try:
            if self.background and self.worker is not None:
                if not self.committed and self.worker.is_alive():
                    try:self._send('rollback')
                    except RuntimeError:pass
                self.worker.join()
                if args[0] is None:self._check()
            elif not self.committed:self.db.rollback()
        finally:self.db.close()

def lineage(db,checkpoint):
    rows=[];seen=set()
    while checkpoint:
        if checkpoint in seen:raise ValueError('cyclic journal ancestry')
        seen.add(checkpoint)
        row=db.execute('SELECT parent,segment,first_id,last_id FROM segments WHERE checkpoint=?',(checkpoint,)).fetchone()
        if row is None:break
        rows.append(row);checkpoint=row[0]
    return rows[::-1],checkpoint

def query(root,kind=None,period=None,limit=30):
    root=Path(root);path=root/'events.sqlite'
    if not path.exists():return dict(coverage=None,events=[])
    with sqlite3.connect(path) as db:
        rows,base=lineage(db,(root/'LATEST').read_text().strip())
        for left,right in zip(rows,rows[1:]):
            if right[2]!=left[3]+1:raise ValueError('journal ancestry gap')
        clauses=[];args=[]
        if kind:clauses.append('kind=?');args.append(kind)
        if period is not None:clauses.append('period=?');args.append(period)
        extra=(' AND '+' AND '.join(clauses)) if clauses else ''
        out=[]
        for _,seg,first,last in reversed(rows):
            q='SELECT payload FROM events WHERE segment=?'+extra+' ORDER BY id DESC LIMIT ?'
            out.extend(json.loads(decode(x[0])) for x in db.execute(q,[seg,*args,max(0,limit-len(out))]))
            if len(out)>=limit:break
        return dict(coverage=dict(base_checkpoint=base,first_id=rows[0][2] if rows else None,last_id=rows[-1][3] if rows else None,segments=len(rows)),events=out)


def verify_archive(root,checkpoint,w):
    archive=w.get('event_archive')
    if not archive:return
    path=Path(root)/'events.sqlite'
    if not path.is_file():raise ValueError('archived events require events.sqlite')
    with sqlite3.connect(path) as db:
        rows,base=lineage(db,checkpoint)
        if not rows or rows[0][2]>archive['first_id'] or rows[-1][3]!=w['event_seq']:raise ValueError('event archive checkpoint coverage mismatch')
        for a,b in zip(rows,rows[1:]):
            if b[2]!=a[3]+1:raise ValueError('event archive segment gap')
