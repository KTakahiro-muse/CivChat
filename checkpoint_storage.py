"""Transparent lossless checkpoint compression, including legacy migration."""
import gzip
import hashlib
import os
import re
import shutil
import tempfile
from pathlib import Path

FILES = ('world.json', 'emotion_history.json')
# U19-c benchmark: gzip level 6 reduced the checkpoint JSON ratio from 0.2005 to 0.1741.
LEVEL = 6
CHUNK = 1024 * 1024


def compressed(path):
    path = Path(path)
    return path.with_name(path.name + '.gz')


def read_bytes(path):
    path = Path(path)
    # A raw file is authoritative until an interrupted migration finishes.
    if path.is_file():
        return path.read_bytes()
    if compressed(path).is_file():
        with gzip.open(compressed(path), 'rb') as stream:
            return stream.read()
    import chunk_storage
    return chunk_storage.read(path)


def write_bytes(path, raw, *, compress=False):
    path = Path(path)
    if not compress:
        path.write_bytes(raw)
        return
    # The checkpoint directory is unpublished until play.commit updates LATEST.
    with compressed(path).open('xb') as stream:
        with gzip.GzipFile(filename='', mode='wb', fileobj=stream,
                           compresslevel=LEVEL, mtime=0) as archive:
            archive.write(raw)


def digest(stream):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(CHUNK), b''):
        h.update(chunk)
    return h.digest()


def compact_file(path):
    """Replace a raw file only after compressed bytes verify; retry is safe."""
    path = Path(path)
    dest = compressed(path)
    if not path.is_file():
        return None
    before = path.stat().st_size
    if dest.exists():
        with path.open('rb') as raw, gzip.open(dest, 'rb') as archive:
            if digest(raw) != digest(archive):
                raise ValueError(f'checkpoint checksum mismatch: {path}')
    else:
        fd, temp = tempfile.mkstemp(prefix=dest.name + '.', suffix='.tmp', dir=path.parent)
        try:
            with os.fdopen(fd, 'wb') as stream, path.open('rb') as raw:
                with gzip.GzipFile(filename='', mode='wb', fileobj=stream,
                                   compresslevel=LEVEL, mtime=0) as archive:
                    shutil.copyfileobj(raw, archive, CHUNK)
                stream.flush()
                os.fsync(stream.fileno())
            with path.open('rb') as raw, gzip.open(temp, 'rb') as archive:
                if digest(raw) != digest(archive):
                    raise ValueError(f'checkpoint checksum mismatch: {path}')
            os.replace(temp, dest)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
    # Also fsync on retry: the previous run may have stopped after rename.
    if hasattr(os, 'O_DIRECTORY'):
        dirfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
    after = dest.stat().st_size
    path.unlink()
    return before, after


def compact_run(root, *, dry_run=False):
    """Offline operation: run no simulation/writes on the target concurrently."""
    root = Path(root)
    marker = (root / 'LATEST').read_text().strip()
    if not re.fullmatch(r'season-[0-9]+(?:-[0-9a-f]+)?', marker) or not (root / marker).is_dir():
        raise ValueError('invalid save marker')
    result = dict(checkpoints=0, files=0, raw_bytes=0, compressed_bytes=0,
                  dry_run=dry_run)
    for folder in sorted(root.iterdir()):
        if not folder.is_dir() or folder.is_symlink() or not re.fullmatch(r'season-[0-9]+(?:-[0-9a-f]+)?', folder.name):
            continue
        touched = False
        for name in FILES:
            path = folder / name
            if not path.is_file() or path.is_symlink():
                continue
            before, after = (path.stat().st_size, 0) if dry_run else compact_file(path)
            result['files'] += 1
            result['raw_bytes'] += before
            result['compressed_bytes'] += after
            touched = True
        result['checkpoints'] += int(touched)
    if dry_run:
        result['compressed_bytes'] = None
    else:
        result['saved_bytes'] = result['raw_bytes'] - result['compressed_bytes']
    return result
