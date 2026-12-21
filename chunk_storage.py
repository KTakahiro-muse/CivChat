"""Immutable, self-contained content-addressed snapshot archives.

Manifests enumerate independently compressed content-defined byte ranges. No
parent snapshots are required to read old history, including after a fork.
"""
import gzip
import hashlib
import io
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
    """Loose (unpacked) path for a chunk. Packed chunks have no such file;
    production readers must use blob_bytes/blob_size/blob_exists instead.
    blob() is kept for loose-store callers and tests that address a loose
    file directly (U19-e design point 1)."""
    if not isinstance(key, str) or not HASH.fullmatch(key):
        raise ValueError('invalid chunk hash')
    return Path(root)/'chunks'/key


# --- U19-e: physical packing -------------------------------------------------
# Logical chunks stay content-addressed and immutable; only their physical
# placement changes. Loose blobs (the hot, just-written form) are sealed into
# immutable pack files under chunks/packs/, indexed by chunks/pack_index.json
# mapping key -> [pack_id, offset, compressed_length]. Publication order is
# crash-safe: pack bytes are fsynced and every packed blob is re-read and
# verified from the pack file before the index that references them is
# atomically published, and loose files are removed only after the index is
# durable. A pack file
# with no index entry is an orphan: never read, reclaimable by
# reclaim_orphans(). Readers prefer the pack, then fall back to the loose
# file, so packed, loose and mixed stores all read identically.
PACK_MAX = 64 * 1024 * 1024
# A stored blob is the gzip form of one raw chunk, and a raw chunk is at
# most MAX bytes, so a legitimate compressed blob stays well under this
# bound (gzip adds only a small overhead to incompressible data). Pack
# index entries naming a longer read are rejected, and no reader ever
# asks a pack file for more than this many bytes for one chunk.
MAX_BLOB = MAX + 64 * 1024
_index_cache = {}


def _packs_dir(root):
    return Path(root)/'chunks'/'packs'


def _index_path(root):
    return Path(root)/'chunks'/'pack_index.json'


def _pack_path(root, pack_id):
    """Pack file for an index entry. The pack id is a content hash; any
    other value (including parent-directory references) is rejected, and
    the resolved path must stay inside the packs directory."""
    if not isinstance(pack_id, str) or not HASH.fullmatch(pack_id):
        raise ValueError('invalid pack id')
    packs = _packs_dir(root).resolve()
    path = (packs/(pack_id + '.pack')).resolve()
    if path.parent != packs:
        raise ValueError('pack path outside pack directory')
    return path


def decompress_chunk(data):
    """Decompress one chunk, enforcing the raw size limit while the
    data is produced: at most MAX+1 bytes are ever materialised, so an
    oversized result is rejected without first expanding it in full."""
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:
        raw = f.read(MAX + 1)
    if len(raw) > MAX:
        raise ValueError('chunk decompressed size exceeds limit')
    return raw


def pack_index(root):
    path = _index_path(root)
    if not path.is_file():
        return {}
    stat = path.stat()
    cache_key = (str(path), stat.st_mtime_ns, stat.st_size)
    if cache_key not in _index_cache:
        data = json.loads(path.read_bytes())
        if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('entries'), dict):
            raise ValueError('invalid pack index')
        for key, entry in data['entries'].items():
            if not HASH.fullmatch(key) or not (isinstance(entry, list) and len(entry) == 3
                    and isinstance(entry[0], str) and HASH.fullmatch(entry[0])
                    and all(type(v) is int and v >= 0 for v in entry[1:])
                    and entry[2] <= MAX_BLOB):
                raise ValueError('invalid pack index entry')
        _index_cache.clear()
        _index_cache[cache_key] = data['entries']
    return _index_cache[cache_key]


def is_packed(root, key):
    return key in pack_index(root)


def blob_bytes(root, key):
    if not isinstance(key, str) or not HASH.fullmatch(key):
        raise ValueError('invalid chunk hash')
    entry = pack_index(root).get(key)
    if entry is not None:
        pack_id, offset, length = entry
        try:
            with _pack_path(root, pack_id).open('rb') as f:
                if offset + length > f.seek(0, os.SEEK_END):
                    raise ValueError('pack entry outside pack file: ' + key)
                f.seek(offset)
                data = f.read(length)
            if len(data) != length:
                raise ValueError('pack entry truncated: ' + key)
            return data
        except (OSError, ValueError):
            # A missing or damaged pack must not hide a readable loose
            # copy (one survives when packing was interrupted after the
            # index was published but before the loose files were
            # removed). Fall back to it; re-raise when there is none.
            loose = blob(root, key)
            if loose.is_file():
                return loose.read_bytes()
            raise
    return blob(root, key).read_bytes()


def blob_size(root, key):
    entry = pack_index(root).get(key)
    if entry is not None and _pack_path(root, entry[0]).is_file():
        return entry[2]
    return blob(root, key).stat().st_size


def blob_exists(root, key):
    """True only when the chunk's bytes are actually on disk: a loose
    file, or a pack file that exists and is large enough to hold the
    index entry's range. An index entry by itself proves nothing."""
    if not isinstance(key, str) or not HASH.fullmatch(key):
        raise ValueError('invalid chunk hash')
    if blob(root, key).is_file():
        return True
    entry = pack_index(root).get(key)
    if entry is None:
        return False
    pack = _pack_path(root, entry[0])
    return pack.is_file() and pack.stat().st_size >= entry[1] + entry[2]


def _publish_index(root, entries):
    path = _index_path(root)
    path.parent.mkdir(exist_ok=True)
    atomic(path, json.dumps(dict(version=1, entries=entries), separators=(',', ':')).encode())
    sync_dir(path.parent)


def pack_loose(root, max_pack_bytes=PACK_MAX):
    """Seal every loose blob not yet in the index into immutable packs.

    Returns counts. Publication order per pack: write the pack file,
    verify every blob from the pack file itself (decompress + raw
    hash == key), publish the index, and only then remove the loose
    files. Because the index is published after verification, a failed
    pack leaves the loose store untouched and readable; the unverified
    pack file stays an unread orphan for reclaim_orphans().
    """
    root = Path(root)
    pool = root/'chunks'
    index = dict(pack_index(root))
    loose = sorted(p.name for p in pool.iterdir()
                   if p.is_file() and HASH.fullmatch(p.name) and p.name not in index) if pool.is_dir() else []
    result = dict(packs=0, blobs=0, bytes=0, loose_remaining=len(loose))
    groups, group, group_bytes = [], [], 0
    for key in loose:
        size = (pool/key).stat().st_size
        if group and group_bytes + size > max_pack_bytes:
            groups.append(group); group, group_bytes = [], 0
        group.append((key, size)); group_bytes += size
    if group:
        groups.append(group)
    packs_dir = _packs_dir(root); packs_dir.mkdir(parents=True, exist_ok=True)
    for group in groups:
        pack_id = sha(''.join(k for k, _ in group).encode())
        pack_path = packs_dir/(pack_id + '.pack')
        entries, offset, payload = {}, 0, bytearray()
        for key, size in group:
            data = (pool/key).read_bytes()
            if len(data) != size:
                raise ValueError('loose blob changed while packing: ' + key)
            entries[key] = [pack_id, offset, size]
            payload.extend(data); offset += size
        payload = bytes(payload)
        # An existing pack file is trusted only if its bytes are exactly
        # the payload: a same-size leftover from an interrupted pack may
        # be corrupt, so size alone never suffices.
        if not (pack_path.is_file() and pack_path.read_bytes() == payload):
            atomic(pack_path, payload, immutable=True)
        sync_dir(packs_dir)
        # Verify from the pack file itself, before the index is
        # published: until publication the pack is an unread orphan, so
        # a verification failure cannot strand the store on a bad pack.
        pack_data = pack_path.read_bytes()
        for key, entry in entries.items():
            raw = decompress_chunk(pack_data[entry[1]:entry[1] + entry[2]])
            if len(raw) > MAX or sha(raw) != key:
                raise ValueError('pack verification failed: ' + key)
        # Index is published only after the pack bytes are durable
        # and verified.
        index.update(entries)
        _publish_index(root, index)
        sync_dir(pool)
        for key in entries:
            (pool/key).unlink()
        sync_dir(pool)
        result['packs'] += 1; result['blobs'] += len(entries); result['bytes'] += len(payload)
    result['loose_remaining'] = sum(1 for p in pool.iterdir()
                                    if p.is_file() and HASH.fullmatch(p.name)) if pool.is_dir() else 0
    return result


def reclaim_orphans(root):
    """Remove pack files no index entry references, and loose duplicates of
    packed blobs (both are unreachable leftovers of an interrupted pack)."""
    root = Path(root)
    index = pack_index(root)
    removed = 0
    packs_dir = _packs_dir(root)
    if packs_dir.is_dir():
        live = {entry[0] + '.pack' for entry in index.values()}
        for f in packs_dir.iterdir():
            if f.is_file() and f.name not in live:
                f.chmod(0o644); f.unlink(); removed += 1
        if removed:
            sync_dir(packs_dir)
    pool = root/'chunks'
    if pool.is_dir():
        dup = [p for p in pool.iterdir() if p.is_file() and HASH.fullmatch(p.name) and p.name in index]
        for p in dup:
            p.unlink()
        if dup:
            sync_dir(pool); removed += len(dup)
    return removed


def migrate_packs(root, dry_run=False):
    """Offline packing of an existing store (U19-e design point 3).

    Logical content is untouched: manifests still name the same chunk keys.
    Verification is per-blob inside pack_loose plus the caller's read-back;
    dry_run only reports how many loose files would be sealed.
    """
    root = Path(root)
    pool = root/'chunks'
    index = pack_index(root)
    loose = [p for p in pool.iterdir() if p.is_file() and HASH.fullmatch(p.name) and p.name not in index] if pool.is_dir() else []
    if dry_run:
        return dict(blobs=len(loose), bytes=sum(p.stat().st_size for p in loose), dry_run=True)
    result = pack_loose(root)
    result['dry_run'] = False
    return result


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
        raw = decompress_chunk(blob_bytes(root,key))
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
        if all(sha(blob_bytes(root,key))==hashes[key] for key in info['chunks']):
            return fields.copy()
        del verified[cache_key]
    out={name:bytearray() for _,_,name in ordered}
    digest=hashlib.sha256();pos=0;hashes={}
    for key in info['chunks']:
        compressed=blob_bytes(root,key)
        if verified is not None:hashes[key]=sha(compressed)
        raw=decompress_chunk(compressed)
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
            if key not in scheduled and not blob_exists(root, key):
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
        if old['bytes']==size and old['sha256']==digest and all(blob_exists(root,k) for k in old['chunks']):
            atomic(reference(path),reference(previous).read_bytes())
            sync_dir(path.parent)
            return old
    keys=list(store_parts(root,pieces_factory()))
    info = dict(version=1, bytes=size, sha256=digest, chunks=keys)
    atomic(reference(path), json.dumps(info,separators=(',',':')).encode())
    sync_dir(path.parent)
    return info


def referenced_keys(root, checkpoint):
    """Only chunk keys reachable from the selected checkpoint and bundled origins."""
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
    return sorted(keys)


def referenced(root, checkpoint):
    """Loose files for referenced chunks. Packed chunks have no loose file;
    callers that must cover them use referenced_keys + blob_bytes, or the
    pack files from referenced_pack_files (fork/package/export paths)."""
    root=Path(root)
    return [blob(root,key) for key in referenced_keys(root,checkpoint) if blob(root,key).is_file()]


def referenced_pack_files(root, keys):
    """Distinct pack files holding any of the given keys."""
    index = pack_index(root)
    return sorted({_pack_path(root, index[key][0]) for key in keys if key in index})


def link_immutable(src, dest):
    """Independently named files, sharing immutable inode data when possible."""
    try:
        os.link(src,dest)
    except OSError:
        shutil.copy2(src,dest)
    return str(dest)


def fork_chunks(source, dest, checkpoint):
    """Reproduce the fork's immutable sharing at pack granularity (U19-e
    design point 2): loose chunks are hardlinked as before; packed chunks
    share by hardlinking the whole pack file they live in, and the dest
    index names only the referenced keys in it. The dest stays
    self-contained and independent once the source is gone; unreferenced
    blobs inside a shared pack are physically present but unreachable
    through the dest index, exactly as extra loose blobs never were."""
    keys=referenced_keys(source,checkpoint)
    if not keys:
        return
    dest=Path(dest); source=Path(source)
    (dest/'chunks').mkdir()
    index=pack_index(source)
    loose=[k for k in keys if k not in index]
    for key in loose:
        link_immutable(blob(source,key),dest/'chunks'/key)
    packed=[k for k in keys if k in index]
    if packed:
        packs_dir=dest/'chunks'/'packs'; packs_dir.mkdir()
        for pack_file in referenced_pack_files(source,packed):
            link_immutable(pack_file,packs_dir/pack_file.name)
        _publish_index(dest,{k:index[k] for k in packed})
        sync_dir(packs_dir)
    sync_dir(dest/'chunks')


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


if __name__ == '__main__':
    # Offline store maintenance (U19-e): python chunk_storage.py pack <root>
    # [--dry-run] | reclaim <root>. Hot writes never pack; sealing is an
    # explicit operational step, like event_archive's archive command.
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('command', choices=['pack', 'reclaim'])
    ap.add_argument('root', type=Path)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    if args.command == 'pack':
        print(json.dumps(migrate_packs(args.root, dry_run=args.dry_run)))
    else:
        print(json.dumps(dict(reclaimed=reclaim_orphans(args.root))))
