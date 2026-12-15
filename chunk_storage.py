"""Immutable, self-contained content-addressed snapshot archives.

Manifests enumerate independently compressed content-defined byte ranges. No
parent snapshots are required to read old history, including after a fork.
"""
import gzip
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

MIN = 32 * 1024
MAX = 256 * 1024
# JSON object/array delimiters offer cheap stable candidates. The following
# bytes decide cuts, so an insertion does not shift every subsequent chunk.
ANCHOR = re.compile(rb'[}\]],(?=["{])')
HASH = re.compile(r'[0-9a-f]{64}')


def reference(path):
    path = Path(path)
    return path.with_name(path.name + '.chunks')


def root_for(path):
    parent = Path(path).parent.parent
    return parent.parent if parent.name == 'origins' else parent


def chunks(raw):
    start = 0
    for match in ANCHOR.finditer(raw):
        pos = match.end()
        while pos - start > MAX:
            yield raw[start:start+MAX]
            start += MAX
        if pos-start >= MIN and hashlib.blake2s(raw[pos:pos+96], digest_size=2).digest()[0] == 0:
            yield raw[start:pos]
            start = pos
    while len(raw)-start > MAX:
        yield raw[start:start+MAX]
        start += MAX
    if start < len(raw):
        yield raw[start:]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def sync_dir(path):
    if hasattr(os, 'O_DIRECTORY'):
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def atomic(path, data, immutable=False):
    fd, tmp = tempfile.mkstemp(prefix=path.name+'.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            if immutable:
                if hasattr(os,'fchmod'):
                    os.fchmod(f.fileno(), 0o444)
                else:
                    os.chmod(tmp,0o444)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def blob(root, key):
    if not isinstance(key, str) or not HASH.fullmatch(key):
        raise ValueError('invalid chunk hash')
    return Path(root)/'chunks'/key


def manifest(path):
    info = json.loads(reference(path).read_bytes())
    if info.get('version') != 1 or not isinstance(info.get('chunks'), list):
        raise ValueError('invalid chunk manifest')
    if not isinstance(info.get('bytes'), int) or info['bytes'] < 0:
        raise ValueError('invalid chunk length')
    if not isinstance(info.get('sha256'), str) or not HASH.fullmatch(info['sha256']):
        raise ValueError('invalid manifest hash')
    for key in info['chunks']:
        blob(root_for(path), key)
    return info


def read(path):
    info = manifest(path)
    root = root_for(path)
    out = bytearray()
    for key in info['chunks']:
        raw = gzip.decompress(blob(root,key).read_bytes())
        if len(raw)>MAX or sha(raw)!=key:
            raise ValueError('chunk checksum mismatch: '+key)
        out.extend(raw)
        if len(out)>info['bytes']:
            raise ValueError('chunk manifest length mismatch')
    if len(out)!=info['bytes'] or sha(out)!=info['sha256']:
        raise ValueError('snapshot checksum mismatch')
    return bytes(out)


def write(path, raw):
    path = Path(path)
    root = root_for(path)
    pool = root/'chunks'
    pool.mkdir(exist_ok=True)
    keys = []
    for part in chunks(raw):
        key = sha(part)
        keys.append(key)
        dest = blob(root,key)
        if not dest.exists():
            atomic(dest, gzip.compress(part, compresslevel=3, mtime=0), immutable=True)
    sync_dir(pool)
    sync_dir(root)
    info = dict(version=1, bytes=len(raw), sha256=sha(raw), chunks=keys)
    atomic(reference(path), json.dumps(info,separators=(',',':')).encode())
    sync_dir(path.parent)
    return info


def referenced(root, checkpoint):
    """Only chunks reachable from the selected checkpoint and bundled origins."""
    root=Path(root)
    files=list((root/checkpoint).glob('*.json.chunks'))
    if (root/'origins').is_dir():
        files.extend(p for p in (root/'origins').glob('*/world.json.chunks') if HASH.fullmatch(p.parent.name))
    keys=set()
    for ref in files:
        original=ref.with_name(ref.name[:-len('.chunks')])
        keys.update(manifest(original)['chunks'])
    return [blob(root,key) for key in sorted(keys)]


def link_immutable(src, dest):
    """Independently named files, sharing immutable inode data when possible."""
    try:
        os.link(src,dest)
    except OSError:
        shutil.copy2(src,dest)
    return str(dest)


def fork_chunks(source, dest, checkpoint):
    files=referenced(source,checkpoint)
    if files:
        (Path(dest)/'chunks').mkdir()
        for src in files:
            link_immutable(src,Path(dest)/'chunks'/src.name)


def migrate(root, dry_run=False):
    """Offline conversion, byte-verification before removal of old files."""
    root=Path(root)
    marker=(root/'LATEST').read_text().strip()
    if not re.fullmatch(r'season-[0-9]+(?:-[0-9a-f]+)?',marker) or not (root/marker).is_dir():
        raise ValueError('invalid save marker')
    from checkpoint_storage import read_bytes, compressed
    paths=[]
    for folder in sorted(root.glob('season-*')):
        if folder.is_dir() and not folder.is_symlink() and re.fullmatch(r'season-[0-9]+(?:-[0-9a-f]+)?',folder.name):
            paths.extend(folder/name for name in ('world.json','emotion_history.json'))
    paths.extend(d/'world.json' for d in sorted((root/'origins').glob('*')) if d.is_dir() and HASH.fullmatch(d.name))
    result=dict(files=0,old_bytes=0,new_blobs=0,dry_run=dry_run)
    for path in paths:
        old=[p for p in (path,compressed(path)) if p.is_file()]
        if not old:
            continue
        result['files']+=1
        result['old_bytes']+=sum(p.stat().st_size for p in old)
        if dry_run:
            continue
        raw=read_bytes(path)
        # On migration, all old copies must match even after an interrupted run.
        for p in old:
            if (gzip.decompress(p.read_bytes()) if p==compressed(path) else p.read_bytes())!=raw:
                raise ValueError('conflicting old snapshot: '+str(p))
        if path.parent.parent.name=='origins' and sha(raw)!=path.parent.name:
            raise ValueError('origin checksum mismatch: '+str(path))
        if not reference(path).is_file():
            write(path,raw)
        if read(path)!=raw:
            raise ValueError('migration verification failed: '+str(path))
        for p in old:
            p.unlink()
        sync_dir(path.parent)
    if (root/'chunks').is_dir():
        result['new_blobs']=sum(1 for p in (root/'chunks').iterdir() if HASH.fullmatch(p.name))
    return result
