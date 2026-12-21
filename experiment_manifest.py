"""Offline, byte-exact manifest of the files needed to resume a committed run.

Not a second checkpoint format. The ordinary loader remains authoritative.
Hash only at an explicit backup boundary, never in the seasonal hot path.
"""
import hashlib
import json
import re
import sqlite3
from pathlib import Path
import chunk_storage
import event_journal
import event_archive
import origin_archive

NAME = 'experiment-manifest.json'
MARKER = re.compile(r'season-[0-9]+(?:-[0-9a-f]+)?')


def marker(root):
    name = (root/'LATEST').read_text().strip()
    if not MARKER.fullmatch(name) or not (root/name).is_dir():
        raise ValueError('invalid checkpoint marker')
    if any((root/('events.sqlite'+suffix)).exists() for suffix in ('-journal','-wal','-shm')):
        raise ValueError('event journal is not idle; finish/recover the transaction first')
    return name


def files(root, name):
    # Historical checkpoint directories and orphan chunks are not needed by
    # play.read or run.fork. The SQLite file itself is retained byte-for-byte.
    selected = {root/'LATEST'}
    for directory in (root/name, root/'origins', root/'evolution_rules', root/'gate_inputs'):
        if directory.is_dir():
            if directory.is_symlink():raise ValueError('symlink in experiment inputs')
            for f in directory.rglob('*'):
                if f.is_symlink():raise ValueError('symlink in experiment inputs')
                if f.is_file() and '__pycache__' not in f.parts:selected.add(f)
    for filename in ('events.sqlite','plan.json',origin_archive.POLICY):
        if (root/filename).exists():selected.add(root/filename)
    # The failed-batch residual sidecar is absorbed into residual_log on
    # read and read back by observation, so a seal that omits it does not
    # reproduce the same residual observations (B7).
    import residuals
    if residuals.failed_path(root).exists():
        selected.add(residuals.failed_path(root))
    selected.update(event_archive.files(root))
    selected.update(chunk_storage.referenced(root,name))
    # Packed chunks are fingerprinted through their pack files + index
    # (the index names exactly which byte ranges belong to the run).
    packs_dir = root/'chunks'/'packs'
    if packs_dir.is_dir():
        selected.update(f for f in packs_dir.iterdir() if f.is_file())
    if chunk_storage._index_path(root).is_file():
        selected.add(chunk_storage._index_path(root))
    for f in selected:
        if not f.is_file() or f.is_symlink() or not f.resolve().is_relative_to(root):
            raise ValueError(f'missing or unsafe experiment file: {f}')
    return sorted(selected)


def fingerprint(root, name):
    rows={}
    for f in files(root,name):
        before=f.stat()
        with f.open('rb') as source:
            h=hashlib.sha256()
            for block in iter(lambda:source.read(1024*1024),b''):h.update(block)
            digest=h.hexdigest()
        after=f.stat()
        if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
            raise ValueError(f'experiment changed during verification: {f}')
        rows[f.relative_to(root).as_posix()]={'bytes':after.st_size,'sha256':digest}
    if marker(root)!=name:raise ValueError('checkpoint changed during verification')
    return rows


def journal_check(root, name, sequence):
    path=root/'events.sqlite'
    if not path.exists():return
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
            raise ValueError('SQLite integrity check failed')
        rows,_=event_journal.lineage(db,name)
        for left,right in zip(rows,rows[1:]):
            if left[3]+1!=right[2]:raise ValueError('journal lineage gap')
        for _,segment,first,last in rows:
            event_archive.check_coverage(root,db,segment,first,last,full=True)
        if rows and rows[-1][3]!=sequence:raise ValueError('journal sequence does not match checkpoint')


def seal(root, *, code_revision=None, loader=None):
    root=Path(root).resolve();name=marker(root)
    if not (root/'evolution_rules').is_dir():
        raise ValueError('seal an independent run with bundled evolution_rules')
    if loader is None:
        from run import load as loader
    w,_=loader(root)
    journal_check(root,name,w['event_seq'])
    data={'version':1,'checkpoint':name,'period':w['period'],'event_seq':w['event_seq'],
          'code_revision':code_revision,'files':fingerprint(root,name)}
    chunk_storage.atomic(root/NAME,json.dumps(data,ensure_ascii=False,indent=2).encode())
    chunk_storage.sync_dir(root)
    return data


def verify(root, *, loader=None):
    root=Path(root).resolve();name=marker(root)
    data=json.loads((root/NAME).read_bytes())
    if data.get('version')!=1 or data.get('checkpoint')!=name:
        raise ValueError('manifest does not match latest checkpoint')
    actual=fingerprint(root,name)
    if actual!=data.get('files'):
        expected=data.get('files',{})
        bad=sorted(k for k in set(actual)|set(expected) if actual.get(k)!=expected.get(k))
        raise ValueError('experiment manifest mismatch: '+', '.join(bad[:10]))
    if loader is None:
        from run import load as loader
    w,_=loader(root)
    if (w['period'],w['event_seq'])!=(data['period'],data['event_seq']):
        raise ValueError('manifest state mismatch')
    journal_check(root,name,w['event_seq'])
    if marker(root)!=name:raise ValueError('checkpoint changed during verification')
    return data
