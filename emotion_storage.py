"""Checkpoint-local lossless emotion archive. Older inline saves still load.

Two dedup formats exist. v1 (marker ``$civchat_emotions_v1``) stores the
whole serialized history through chunk_storage.write_parts and its marker
is the SHA-256 of the stored byte stream. v2 (marker
``$civchat_emotions_v2``, U19-f differential writes) stores one segment per
actor (``dumps(actor) + b':' + dumps(rows)``); unchanged actors reuse the
previous checkpoint's segment chunks, digest and length without being
re-serialized or re-hashed. A plain SHA-256 over the whole stream cannot be
composed from per-actor pieces, so the v2 marker is a root digest over the
ordered per-segment SHA-256 digests. The logical content is unchanged:
restore() reassembles and verifies every segment (chunk hashes, segment
digests, root digest, total length) before parsing it. The v2 manifest
keeps the chunk-manifest shape (version/bytes/sha256/chunks) so
chunk_storage.referenced() and storage_profile keep working; its sha256
field carries the root digest, so chunk_storage.read() must not be used
for emotion_history.json of a v2 checkpoint. v1 checkpoints still restore
through the original path below.
"""
import gzip
import hashlib
import json
from pathlib import Path

from fast_storage import dumps, loads
import checkpoint_storage as storage
KEY = '$civchat_emotions_v1'
KEY2 = '$civchat_emotions_v2'
FILE = 'emotion_history.json'

# Bytes processed by the most recent differential split, for measurement.
last_split_stats = {}
# Memo of the last differential split in this process:
# dict(folder=str, entries={actor: (rows_object, segment)}). It lets plain
# (untracked) row lists prove "unchanged" by object identity; production
# worlds carry HistoryRows, whose append tracking is exact and does not
# rely on this memo.
_last_memo = None


def split(folder, w, *, compress=False, dedup=False, previous=None):
    if 'emotion_records' not in w:
        return w
    if dedup:
        return _split_differential(Path(folder), w, previous)
    raw = dumps(w['emotion_records'])
    digest = hashlib.sha256(raw).hexdigest()
    storage.write_bytes(Path(folder) / FILE, raw, compress=compress)
    state = w.copy()
    # Replace at the original position to preserve serialized logical key order.
    state['emotion_records'] = {KEY: digest}
    return state


def _segment_for(actor, rows):
    import world_parts
    parts = list(world_parts.parts(rows))
    seg = dumps(actor) + b':' + b''.join(parts)
    import chunk_storage
    pieces = list(chunk_storage._part_chunks([dumps(actor) + b':'] + parts))
    return seg, pieces


def _reusable_segment(actor, rows, prev_segments, memo_entries):
    """Return the previous segment for actor iff rows are provably unchanged."""
    seg = prev_segments.get(actor)
    if seg is None or seg['rows'] != len(rows):
        return None
    from emotions import HistoryRows
    if isinstance(rows, HistoryRows):
        # Exact path: a committed/restored baseline with no appends and no
        # non-append mutation since. Any other shape is re-serialized.
        if rows._baseline and rows._appended == 0 and not rows._dirty:
            return seg
        return None
    # Plain lists carry no tracking. Accept only the identical list object
    # seen by the previous split in this process, with matching length and
    # identical boundary rows; anything else is re-serialized.
    entry = memo_entries.get(actor)
    if entry is not None and entry[0] is rows and len(rows) == entry[1]:
        if not rows or (rows[0] is entry[2] and rows[-1] is entry[3]):
            return seg
    return None


def _split_differential(folder, w, previous):
    global _last_memo
    import chunk_storage

    records = w['emotion_records']
    path = folder / FILE
    root = chunk_storage.root_for(path)

    prev_info = None
    prev_segments = {}
    if previous is not None:
        try:
            candidate = json.loads(chunk_storage.reference(Path(previous) / FILE).read_bytes())
            if candidate.get('emotion_format') == 2:
                prev_info = candidate
                prev_segments = {
                    actor: dict(digest=digest, bytes=size, rows=n, chunks=list(keys))
                    for actor, digest, size, n, keys in candidate['segments']
                }
        except Exception:
            prev_info = None
            prev_segments = {}
    memo_entries = {}
    if _last_memo is not None and previous is not None and _last_memo['folder'] == str(previous):
        memo_entries = _last_memo['entries']

    segments = []          # per-actor segment dicts, in stream order
    changed_pieces = []    # byte pieces that must go through the chunk store
    changed_spans = []     # (segment index, start, count) into changed_pieces keys
    serialized = hashed = 0
    reused = 0
    for actor, rows in records.items():
        seg = _reusable_segment(actor, rows, prev_segments, memo_entries)
        if seg is not None:
            seg = dict(seg)
            reused += 1
        else:
            seg_bytes, pieces = _segment_for(actor, rows)
            seg = dict(digest=hashlib.sha256(seg_bytes).hexdigest(),
                       bytes=len(seg_bytes), rows=len(rows), chunks=None)
            changed_spans.append((len(segments), len(changed_pieces), len(pieces)))
            changed_pieces.extend(pieces)
            serialized += len(seg_bytes)
            hashed += len(seg_bytes)
        segments.append(seg)

    # Root digest over the ordered segment digests (see module docstring).
    root_hasher = hashlib.sha256()
    for seg in segments:
        root_hasher.update(bytes.fromhex(seg['digest']))
    root_digest = root_hasher.hexdigest()
    hashed += 32 * len(segments)

    separators = [b'{', b',', b'}'] if segments else [b'{}']
    keys = list(chunk_storage.store_parts(root, iter(changed_pieces + separators)))
    piece_keys = keys[:len(changed_pieces)]
    for index, start, count in changed_spans:
        segments[index]['chunks'] = piece_keys[start:start + count]
    open_key = chunk_storage.sha(b'{') if segments else chunk_storage.sha(b'{}')
    comma_key = chunk_storage.sha(b',')
    close_key = chunk_storage.sha(b'}')

    chunks = []
    total = 2
    for i, seg in enumerate(segments):
        if i:
            chunks.append(comma_key)
            total += 1
        else:
            chunks.append(open_key)
        chunks.extend(seg['chunks'])
        total += seg['bytes']
    if segments:
        chunks.append(close_key)
    else:
        chunks.append(open_key)
        total = 2

    info = dict(version=1, bytes=total, sha256=root_digest, chunks=chunks,
                emotion_format=2,
                segments=[[actor, seg['digest'], seg['bytes'], seg['rows'], seg['chunks']]
                          for actor, seg in zip(records, segments)])
    reference = chunk_storage.reference(path)
    # U19-e (chunk packing) adds blob_exists/blob_bytes; prefer them when
    # present so packed stores work whichever unit merges first.
    blob_exists = getattr(chunk_storage, 'blob_exists', None) or (
        lambda r, k: chunk_storage.blob(r, k).is_file())
    if (prev_info is not None and prev_info['bytes'] == total
            and prev_info['sha256'] == root_digest and prev_info['chunks'] == chunks
            and all(blob_exists(root, k) for k in chunks)):
        chunk_storage.atomic(reference, chunk_storage.reference(Path(previous) / FILE).read_bytes())
    else:
        chunk_storage.atomic(reference, json.dumps(info, separators=(',', ':')).encode())
    chunk_storage.sync_dir(folder)

    from emotions import HistoryRows
    entries = {}
    for actor, rows in records.items():
        if isinstance(rows, HistoryRows):
            rows._note_committed()
        entries[actor] = (rows, len(rows),
                          rows[0] if rows else None, rows[-1] if rows else None)
    _last_memo = dict(folder=str(folder), entries=entries)
    last_split_stats.clear()
    last_split_stats.update(
        serialized_bytes=serialized, hashed_bytes=hashed,
        total_bytes=total, changed_actors=len(changed_spans),
        reused_actors=reused)
    state = w.copy()
    state['emotion_records'] = {KEY2: root_digest}
    return state


def restore(folder, w):
    marker = w.get('emotion_records')
    if not isinstance(marker, dict) or len(marker) != 1:
        return w
    if set(marker) == {KEY2}:
        return _restore_differential(Path(folder), w, marker[KEY2])
    if set(marker) != {KEY}:
        return w
    raw = storage.read_bytes(Path(folder) / FILE)
    if hashlib.sha256(raw).hexdigest() != marker[KEY]:
        raise ValueError('emotion archive checksum mismatch')
    history = loads(raw)
    if not isinstance(history, dict):
        raise ValueError('invalid emotion archive')
    from emotions import HistoryRows
    w['emotion_records'] = {k: HistoryRows(rows) for k, rows in history.items()}
    for rows in w['emotion_records'].values():
        rows._note_committed()
    return w


def _restore_differential(folder, w, root_digest):
    import chunk_storage
    path = folder / FILE
    info = json.loads(chunk_storage.reference(path).read_bytes())
    if info.get('emotion_format') != 2 or info.get('sha256') != root_digest:
        raise ValueError('emotion archive checksum mismatch')
    root = chunk_storage.root_for(path)
    blob_bytes = getattr(chunk_storage, 'blob_bytes', None) or (
        lambda r, k: chunk_storage.blob(r, k).read_bytes())
    history = {}
    chunks = []
    total = 2
    root_hasher = hashlib.sha256()
    for i, (actor, digest, size, _n, keys) in enumerate(info['segments']):
        seg = bytearray()
        for key in keys:
            raw = gzip.decompress(blob_bytes(root, key))
            if len(raw) > chunk_storage.MAX or chunk_storage.sha(raw) != key:
                raise ValueError('chunk checksum mismatch: ' + key)
            seg.extend(raw)
        if len(seg) != size or hashlib.sha256(seg).hexdigest() != digest:
            raise ValueError('emotion segment checksum mismatch')
        # The key is a JSON string; find its closing quote (escape-aware)
        # rather than the first colon, which may occur inside the name.
        pos = 1
        while True:
            pos = seg.index(b'"', pos)
            backslashes = 0
            j = pos - 1
            while j >= 0 and seg[j:j + 1] == b'\\':
                backslashes += 1
                j -= 1
            if backslashes % 2 == 0:
                break
            pos += 1
        if seg[pos + 1:pos + 2] != b':' or loads(bytes(seg[:pos + 1])) != actor:
            raise ValueError('emotion segment actor mismatch')
        history[actor] = loads(bytes(seg[pos + 2:]))
        root_hasher.update(bytes.fromhex(digest))
        chunks.append(chunk_storage.sha(b'{' if i == 0 else b','))
        chunks.extend(keys)
        total += size + (1 if i else 0)
    if info['segments']:
        chunks.append(chunk_storage.sha(b'}'))
    else:
        chunks.append(chunk_storage.sha(b'{}'))
        total = 2
    if (root_hasher.hexdigest() != root_digest or chunks != info['chunks']
            or total != info['bytes']):
        raise ValueError('emotion archive checksum mismatch')
    from emotions import HistoryRows
    w['emotion_records'] = {k: HistoryRows(rows) for k, rows in history.items()}
    for rows in w['emotion_records'].values():
        rows._note_committed()
    return w
