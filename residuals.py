"""Append-only recording layer for residuals.

Simulation code does not read residual_log. Accumulation thresholds are
operational settings for readers and are stored outside the world record.
"""

from copy import deepcopy
import hashlib
import json


def digest_payload(payload):
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                         separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def append(w, *, site, kind, ref, reason, payload):
    entry = dict(period=w['period'], site=site, kind=kind, ref=deepcopy(ref),
                 reason=reason, payload=deepcopy(payload),
                 payload_digest=digest_payload(payload), classified_as=None)
    w.setdefault('residual_log', []).append(entry)
    return entry


def entries(w):
    return deepcopy(w.get('residual_log', []))


def by_site(w, site):
    return [deepcopy(entry) for entry in w.get('residual_log', [])
            if entry['site'] == site]


def unclassified(w):
    return [deepcopy(entry) for entry in w.get('residual_log', [])
            if entry['classified_as'] is None]
