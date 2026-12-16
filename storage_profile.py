"""Read-only checkpoint measurements and logical invariant checks."""
import hashlib
import json
import re
import sys
from pathlib import Path

import checkpoint_storage
import chunk_storage


def manifest_for(path):
    if chunk_storage.reference(path).is_file():
        return chunk_storage.manifest(path)
    return None


def _legacy_bytes(path):
    if path.is_file():
        return path.stat().st_size
    if checkpoint_storage.compressed(path).is_file():
        return len(checkpoint_storage.read_bytes(path))
    raise FileNotFoundError(path)


def logical_bytes(path):
    manifest = manifest_for(path)
    return manifest['bytes'] if manifest is not None else _legacy_bytes(path)


def _profile_part(path, seen):
    manifest = manifest_for(path)
    if manifest is None:
        try:
            logical = _legacy_bytes(path)
        except FileNotFoundError:
            logical = None
        return dict(logical=logical, refs=None, new_refs=None, new_blob_bytes=None,
                    ref_blob_bytes=None, reuse=None)

    root = chunk_storage.root_for(path)
    refs = dict.fromkeys(manifest['chunks'])
    new_refs = new_blob_bytes = ref_blob_bytes = 0
    for key in refs:
        size = chunk_storage.blob(root, key).stat().st_size
        ref_blob_bytes += size
        if key not in seen:
            seen.add(key)
            new_refs += 1
            new_blob_bytes += size
    return dict(logical=manifest['bytes'], refs=len(refs), new_refs=new_refs,
                new_blob_bytes=new_blob_bytes, ref_blob_bytes=ref_blob_bytes,
                reuse=1 - new_blob_bytes / ref_blob_bytes if ref_blob_bytes else 0.0)


def profile_run(root):
    root = Path(root)
    seen = set()
    checkpoints = []
    totals = dict(logical=0, new_blob_bytes=0)
    for folder in sorted(root.glob('season-*')):
        if not folder.is_dir():
            continue
        emotion = _profile_part(folder / 'emotion_history.json', seen)
        world = _profile_part(folder / 'world.json', seen)
        report = folder / 'report.json'
        checkpoints.append(dict(name=folder.name, emotion=emotion, world=world,
                                report_bytes=report.stat().st_size if report.is_file() else None))
        for part in (emotion, world):
            for key in totals:
                if part[key] is not None:
                    totals[key] += part[key]

    store = dict(bytes=0, files=0)
    for path in (root / 'chunks').rglob('*'):
        if path.is_file():
            store['bytes'] += path.stat().st_size
            store['files'] += 1
    return dict(checkpoints=checkpoints, store=store, totals=totals)


_WHITESPACE = re.compile(rb'[ \t\r\n]*')
_STRING = re.compile(rb'"(?:[^"\\\x00-\x1f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"')
_SCALAR = re.compile(rb'true|false|null|-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?')


def world_key_spans(raw):
    """Return byte ranges for the values of a JSON object's top-level keys."""
    spans = {}

    def whitespace(pos):
        return _WHITESPACE.match(raw, pos).end()

    def string(pos):
        match = _STRING.match(raw, pos)
        if match is None:
            raise ValueError('invalid JSON string')
        return json.loads(match[0]), match.end()

    def value(pos):
        token = raw[pos:pos + 1]
        if token == b'"':
            return string(pos)[1]
        if token in (b'{', b'['):
            return container(pos)
        match = _SCALAR.match(raw, pos)
        if match is None:
            raise ValueError('invalid JSON value')
        return match.end()

    def container(pos, capture=False):
        is_object = raw[pos:pos + 1] == b'{'
        close = b'}' if is_object else b']'
        pos = whitespace(pos + 1)
        if raw[pos:pos + 1] == close:
            return pos + 1
        while True:
            if is_object:
                key, pos = string(pos)
                pos = whitespace(pos)
                if raw[pos:pos + 1] != b':':
                    raise ValueError('expected JSON colon')
                pos = whitespace(pos + 1)
            end = value(pos)
            if capture:
                spans[key] = pos, end
            pos = whitespace(end)
            separator = raw[pos:pos + 1]
            if separator == close:
                return pos + 1
            if separator != b',':
                raise ValueError('expected JSON comma or closing delimiter')
            pos = whitespace(pos + 1)

    start = whitespace(0)
    if raw[start:start + 1] != b'{':
        raise ValueError('expected JSON object')
    if whitespace(container(start, capture=True)) != len(raw):
        raise ValueError('trailing data after JSON object')
    return spans


def world_key_sizes(raw):
    return {key: end - start for key, (start, end) in world_key_spans(raw).items()}


def emotion_prefix_violations(prev, next):
    violations = []
    for actor, rows in prev.items():
        if actor not in next:
            violations.append((actor, 0, 'missing_actor'))
        elif len(next[actor]) < len(rows):
            violations.append((actor, len(next[actor]), 'shorter'))
        else:
            for i, (before, after) in enumerate(zip(rows, next[actor])):
                if before != after:
                    violations.append((actor, i, 'changed'))
                    break
    return violations


def logical_digest(obj):
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                     allow_nan=False).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


if __name__ == '__main__':
    print(json.dumps(profile_run(Path(sys.argv[1])), indent=1))
