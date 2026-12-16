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
    start=0
    cursor=MIN-2
    # Ignore anchors that cannot possibly be selected. Their traversal has no
    # effect on boundaries; after a cut, jump directly to the next minimum.
    while True:
        match=ANCHOR.search(raw,cursor)
        if match is None:break
        pos=match.end()
        while pos-start>MAX:
            yield raw[start:start+MAX]
            start+=MAX
        if pos-start>=MIN and hashlib.blake2s(raw[pos:pos+96],digest_size=2).digest()[0]==0:
            yield raw[start:pos]
            start=pos
            cursor=start+MIN-2
        else:
            cursor=max(pos,start+MIN-2)
    while len(raw)-start>MAX:
        yield raw[start:start+MAX]
        start+=MAX
    if start<len(raw):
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
        if not isinstance(key,str) or not HASH.fullmatch(key):raise ValueError('invalid chunk hash')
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


def read_ranges(path,ranges,expected_sha, *, verified=None):
    """Verify every immutable chunk and the full snapshot, retain only slices."""
    info=manifest(path)
    if info['sha256']!=expected_sha:raise ValueError('snapshot checksum mismatch')
    root=root_for(path)
    ordered=sorted((start,end,name) for name,(start,end) in ranges.items())
    if any(type(a) is not int or type(b) is not int or not 0<=a<b<=info['bytes'] for a,b,_ in ordered):
        raise ValueError('invalid snapshot range')
    # A process-local proof is reusable only after reading and hashing every
    # compressed blob again. File metadata alone is not a corruption check.
    # The first pass proves the decoded SHA and each chunk; identical compressed
    # bytes imply identical decoded bytes, even across an external gate wait.
    cache_key=(str(Path(path).resolve()),expected_sha,tuple(ordered),tuple(info['chunks']),info['bytes'])
    if verified is not None and cache_key in verified:
        hashes,fields=verified[cache_key]
        if all(sha(blob(root,key).read_bytes())==hashes[key] for key in info['chunks']):
            return fields.copy()
        del verified[cache_key]
    out={name:bytearray() for _,_,name in ordered}
    digest=hashlib.sha256();pos=0;hashes={}
    for key in info['chunks']:
        compressed=blob(root,key).read_bytes()
        if verified is not None:hashes[key]=sha(compressed)
        raw=gzip.decompress(compressed)
        if len(raw)>MAX or sha(raw)!=key:raise ValueError('chunk checksum mismatch: '+key)
        end=pos+len(raw)
        if end>info['bytes']:raise ValueError('chunk manifest length mismatch')
        digest.update(raw)
        for a,b,name in ordered:
            if a<end and b>pos:
                out[name].extend(raw[max(a-pos,0):min(b-pos,len(raw))])
        pos=end
    if pos!=info['bytes'] or digest.hexdigest()!=expected_sha:raise ValueError('snapshot checksum mismatch')
    fields={name:bytes(part) for name,part in out.items()}
    if verified is not None:verified[cache_key]=(hashes,fields.copy())
    return fields


def store_parts(root,parts):
    """Store ordered immutable byte parts. Consume fully before publishing."""
    root=Path(root);pool=root/'chunks';pool.mkdir(exist_ok=True)
    from concurrent.futures import ThreadPoolExecutor
    from collections import deque
    pending=deque();scheduled=set()
    workers=max(1,min(8,int(os.environ.get('CIVCHAT_CHUNK_WORKERS','4'))))
    def store(dest,part):
        # U19-c raised gzip from 3 to 6 (checkpoint JSON ratio 0.2005 -> 0.1741).
        # Blob identity uses the raw-content hash, so existing stores remain valid.
        atomic(dest,gzip.compress(part,compresslevel=6,mtime=0),immutable=True)
    # Each worker still fsyncs its data. Bounded submissions overlap hashing,
    # compression and disk latency; the manifest is never published early.
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for part in parts:
            key=sha(part)
            dest=pool/key
            if key not in scheduled and not dest.exists():
                scheduled.add(key)
                if workers==1:store(dest,part)
                else:
                    pending.append(executor.submit(store,dest,part))
                    if len(pending)>=2*workers:pending.popleft().result()
            yield key
        for job in pending:job.result()
    sync_dir(pool)
    sync_dir(root)

def write(path, raw, *, previous=None, digest=None):
    path = Path(path)
    root = root_for(path)
    pool = root/'chunks'
    pool.mkdir(exist_ok=True)
    digest=sha(raw) if digest is None else digest
    return _publish(path, len(raw), digest, lambda: chunks(raw), previous)


def _part_chunks(parts):
    buffer = bytearray()
    for part in parts:
        if len(part) > MAX:
            if buffer:
                yield bytes(buffer)
                buffer.clear()
            yield from chunks(part)
        else:
            if buffer and len(buffer) + len(part) > MAX:
                yield bytes(buffer)
                buffer.clear()
            buffer.extend(part)
            if len(buffer) >= MIN:
                yield bytes(buffer)
                buffer.clear()
    if buffer:
        yield bytes(buffer)


def write_parts(path, parts, *, previous=None):
    """Store ordered byte parts, grouping small parts and splitting oversized ones."""
    digest = hashlib.sha256()
    size = 0
    for part in parts:
        size += len(part)
        digest.update(part)
    return _publish(Path(path), size, digest.hexdigest(), lambda: _part_chunks(parts), previous)


def _publish(path, size, digest, pieces_factory, previous):
    root = root_for(path)
    if previous is not None and root_for(previous)==root and reference(previous).is_file():
        old=manifest(previous)
        if old['bytes']==size and old['sha256']==digest and all(blob(root,k).is_file() for k in old['chunks']):
            atomic(reference(path),reference(previous).read_bytes())
            sync_dir(path.parent)
            return old
    keys=list(store_parts(root,pieces_factory()))
    info = dict(version=1, bytes=size, sha256=digest, chunks=keys)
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
    import origin_archive
    for directory in (root/'origins').glob('*'):
        if HASH.fullmatch(directory.name) and (directory/origin_archive.FILE).is_file():
            keys.update(origin_archive.keys(directory,directory.name))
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
