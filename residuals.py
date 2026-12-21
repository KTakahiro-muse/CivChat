"""Append-only recording layer for residuals.

Simulation code does not read residual_log. Accumulation thresholds are
operational settings for readers and are stored outside the world record.
"""

from copy import deepcopy
import hashlib
import itertools
import json
import os
from pathlib import Path
import tempfile


# Durable sidecar for residuals from batches that failed before publication.
# A failed batch never moves LATEST, so these entries cannot live only in the
# discarded in-memory world. play.read absorbs them into residual_log and a
# later successful commit removes the absorbed lines from the sidecar.
FAILED_BATCH_FILE = 'residual_failures.jsonl'


def digest_payload(payload):
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                         separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


_occurrence_counter = itertools.count()


def new_entry(w, *, site, kind, ref, reason, payload):
    # occurrence_id distinguishes independent occurrences of otherwise
    # identical residuals: absorb_failed deduplicates on the whole entry,
    # so without it a genuine recurrence from a separate attempt would be
    # silently merged into the first one (B4). The counter makes each call
    # unique within a process; the seed/period mix keeps the value stable
    # for the same call sequence in a fresh process.
    material = '{}:{}:{}'.format(w.get('seed'), next(_occurrence_counter),
                                 w['period'])
    occurrence_id = int.from_bytes(
        hashlib.sha256(material.encode('utf-8')).digest()[:8], 'big')
    return dict(period=w['period'], site=site, kind=kind, ref=deepcopy(ref),
                reason=reason, payload=deepcopy(payload),
                payload_digest=digest_payload(payload), classified_as=None,
                occurrence_id=occurrence_id)


def append(w, *, site, kind, ref, reason, payload):
    entry = new_entry(w, site=site, kind=kind, ref=ref, reason=reason,
                      payload=payload)
    w.setdefault('residual_log', []).append(entry)
    # Return a copy: the log is append-only, and a caller mutating the
    # returned entry must not rewrite the stored record (B5).
    return deepcopy(entry)


def _canonical(entry):
    return json.dumps(entry, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'))


def _sync_dir(path):
    if not hasattr(os, 'O_DIRECTORY'):
        return
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def failed_path(root):
    return Path(root) / FAILED_BATCH_FILE


def record_failed_batch(root, new_entries):
    """Append residual entries durably without publishing a checkpoint."""
    if not new_entries:
        return 0
    path = failed_path(root)
    with path.open('a', encoding='utf-8') as stream:
        for entry in new_entries:
            stream.write(_canonical(entry) + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    _sync_dir(path.parent)
    return len(new_entries)


def failed_entries(root):
    path = failed_path(root)
    if not path.is_file():
        return []
    lines = [line for line in path.read_text(encoding='utf-8').splitlines()
             if line.strip()]
    out = []
    for index, line in enumerate(lines):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            # A crash mid-append can leave one torn final line. Losing the
            # whole sidecar over it would hide every intact residual, so
            # only a torn tail is skipped; corruption anywhere else is a
            # real error and still raises (B6).
            if index == len(lines) - 1:
                break
            raise ValueError('corrupt failed-batch residual line') from None
        if not isinstance(entry, dict):
            raise ValueError('invalid failed-batch residual entry')
        out.append(entry)
    return out


def absorb_failed(root, w):
    """Copy sidecar entries into the world, deduplicated by exact entry."""
    pending = failed_entries(root)
    if not pending:
        return 0
    existing = {_canonical(entry) for entry in w.get('residual_log', [])}
    added = 0
    for entry in pending:
        if _canonical(entry) in existing:
            continue
        w.setdefault('residual_log', []).append(deepcopy(entry))
        existing.add(_canonical(entry))
        added += 1
    return added


def clear_failed(root, w):
    """Drop sidecar entries that are now durable in the world's log."""
    path = failed_path(root)
    if not path.is_file():
        return 0
    pending = failed_entries(root)
    durable = {_canonical(entry) for entry in w.get('residual_log', [])}
    kept = [entry for entry in pending if _canonical(entry) not in durable]
    removed = len(pending) - len(kept)
    if not removed:
        return 0
    if not kept:
        path.unlink()
        _sync_dir(path.parent)
        return removed
    fd, tmp = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp',
                               dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            for entry in kept:
                stream.write(_canonical(entry) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    _sync_dir(path.parent)
    return removed


def _verified(entry):
    """Re-check the stored payload digest before handing an entry out (B5)."""
    if entry.get('payload_digest') != digest_payload(entry.get('payload')):
        raise ValueError('residual payload digest mismatch')
    return entry


def entries(w):
    return [deepcopy(_verified(entry)) for entry in w.get('residual_log', [])]


def by_site(w, site):
    return [deepcopy(_verified(entry)) for entry in w.get('residual_log', [])
            if entry['site'] == site]


def unclassified(w):
    return [deepcopy(_verified(entry)) for entry in w.get('residual_log', [])
            if entry['classified_as'] is None]
