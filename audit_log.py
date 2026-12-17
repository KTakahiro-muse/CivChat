"""External audit log format (next-package unit N2, design 6.1).

The execution-base side of the two-layer record split (design 6).
Where the in-world archive is part of the world -- finite, losable,
read only through in-world rights -- this log exists solely for
verification and research: a compressed record must expand back to
the exact original event sequence without consulting the world.

Formalized here:

- Dictionaries are immutable, content-addressed objects held in an
  append-only registry. A record names the dictionary that was
  actually applied, by identifier derived from its content; an old
  definition is never overwritten -- a revised definition is a new
  registry entry, and old records keep expanding (design 6.1).
- Version identifiers are separated. The record header carries only
  execution-base versions: the record format version, the dictionary
  identifier and the executor version. World-internal versions (an
  institution's identity and revision, an invented mechanism's
  revision) live inside event payloads and are opaque to this module.
- Expansion is a pure function of the record and the registry: it
  consumes no RNG, reads no world state, touches no files and
  re-evaluates no subject's decision. The expander is not the
  institution executor.
- Every compressed record carries expanded_events_hash, the hash of
  the expanded event sequence, so an expansion can be checked
  without trusting the compressor. Compression never changes the
  relative order or atomicity of events, and event IDs are whatever
  the recorder assigned -- they do not depend on how many records
  the events were packed into.
- The experiment conditions (design 6.1) are kept as an immutable,
  hash-sealed document: initial state hash, executor version,
  vocabulary and generator versions, exploration budget, background
  sector conditions, RNG seed and stream-structure hash, the record
  of interventions (design 6.6: gate answers and mechanism flags, by
  hash) and the observation conditions (event schema version,
  dictionary hash, classifier version).

On compression method: design 6.1 makes the dictionary's place in
the external log an engineering measurement, not a semantic choice.
Measured on 200,000 real events (run_main_off_2026-12-16) the
dictionary's gain over plain zlib falls with record size -- about
40% for single-event records, 13% at 64 events, and 0.4% at the
4,096-event block size the archive actually uses. So 'generic' is
the default packing here; 'dictionary' stays a supported method for
small records and for the cases where a versioned record definition
is itself the object of study, and the per-payload dictionary in
event_codec (where records are single events) is untouched.
"""

import base64
import hashlib
import json
import zlib
from pathlib import Path

FORMAT_VERSION = 1
METHODS = ('dictionary', 'generic', 'store')
CONDITIONS_NAME = 'audit_conditions.json'


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'))


def digest(obj):
    return hashlib.sha256(_canonical(obj).encode('utf-8')).hexdigest()


def _hash_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


class DictionaryRegistry:
    """Append-only registry of immutable compression dictionaries.

    An entry's identifier is derived from its content hash and its
    optional base entry, so an identifier can never be rebound to
    different bytes: registering the same content again returns the
    same identifier, and revised content is a new entry. An entry may
    name a base entry; the effective dictionary is the base's
    effective bytes followed by the entry's own content, so layered
    dictionary references resolve completely at expansion time.
    """

    def __init__(self):
        self._entries = {}  # id -> (content bytes, base id or None)

    def register(self, content, *, base=None):
        content = bytes(content)
        if base is not None and base not in self._entries:
            raise ValueError(f'unknown base dictionary: {base}')
        ident = digest({'base': base, 'content_hash': _hash_bytes(content)})
        existing = self._entries.get(ident)
        if existing is not None:
            if existing != (content, base):
                raise ValueError('dictionary identifier collision')
            return ident
        self._entries[ident] = (content, base)
        return ident

    def __contains__(self, ident):
        return ident in self._entries

    def __len__(self):
        return len(self._entries)

    def content_hash(self, ident):
        if ident not in self._entries:
            raise ValueError(f'unknown dictionary: {ident}')
        return _hash_bytes(self._entries[ident][0])

    def resolve(self, ident):
        """Effective dictionary bytes, base chain fully resolved."""
        chain = []
        seen = set()
        current = ident
        while current is not None:
            if current in seen:
                raise ValueError('dictionary base cycle')
            seen.add(current)
            entry = self._entries.get(current)
            if entry is None:
                raise ValueError(f'unknown dictionary: {current}')
            chain.append(entry[0])
            current = entry[1]
        return b''.join(reversed(chain))

    def document(self):
        """Canonical, serializable form of the whole registry."""
        return {'dictionaries': {
            ident: {'base': base,
                    'content_b64': base64.b64encode(content).decode('ascii'),
                    'content_hash': _hash_bytes(content)}
            for ident, (content, base) in sorted(self._entries.items())}}

    @classmethod
    def from_document(cls, document):
        registry = cls()
        for ident, entry in document.get('dictionaries', {}).items():
            content = base64.b64decode(entry['content_b64'])
            if _hash_bytes(content) != entry['content_hash']:
                raise ValueError('dictionary content hash mismatch')
            if digest({'base': entry['base'],
                       'content_hash': entry['content_hash']}) != ident:
                raise ValueError('dictionary identifier mismatch')
            registry._entries[ident] = (content, entry['base'])
        for ident in registry._entries:
            registry.resolve(ident)  # every base chain must resolve
        return registry

    def registry_hash(self):
        return digest({ident: self.content_hash(ident)
                       for ident in sorted(self._entries)})


def expanded_bytes(events):
    """The canonical expanded form: one canonical JSON object per
    event, in recorded order, joined by newlines."""
    return '\n'.join(_canonical(event) for event in events).encode('utf-8')


def expanded_events_hash(events):
    return _hash_bytes(expanded_bytes(events))


def compress_events(events, registry=None, dictionary=None, *,
                    executor_version, method='generic'):
    """Pack an event sequence into one audit record (a plain dict).

    The header carries execution-base versions only. The payload is
    compressed without reference to any world state.
    """
    events = list(events)
    raw = expanded_bytes(events)
    if method == 'dictionary':
        if registry is None or dictionary is None:
            raise ValueError('dictionary method needs a registry and '
                             'a dictionary identifier')
        compressor = zlib.compressobj(level=6, zdict=registry.resolve(dictionary))
        payload = compressor.compress(raw) + compressor.flush()
    elif method == 'generic':
        payload = zlib.compress(raw, level=6)
    elif method == 'store':
        payload = raw
    else:
        raise ValueError(f'unknown audit log method: {method!r}')
    return {'format': FORMAT_VERSION,
            'method': method,
            'dictionary': dictionary if method == 'dictionary' else None,
            'executor': executor_version,
            'event_count': len(events),
            'expanded_events_hash': _hash_bytes(raw),
            'payload': base64.b64encode(payload).decode('ascii')}


def expand_events(record, registry=None):
    """Expand an audit record back to the original event sequence.

    Pure: depends only on the record and the registry. Verifies the
    expanded sequence against the hash and count carried in the
    record header; any mismatch raises instead of returning
    approximately-right events.
    """
    if record.get('format') != FORMAT_VERSION:
        raise ValueError(f"unknown audit log format: {record.get('format')!r}")
    payload = base64.b64decode(record['payload'])
    method = record.get('method')
    try:
        if method == 'dictionary':
            if registry is None:
                raise ValueError('dictionary record needs a registry to expand')
            decompressor = zlib.decompressobj(
                zdict=registry.resolve(record['dictionary']))
            raw = decompressor.decompress(payload) + decompressor.flush()
            if not decompressor.eof or decompressor.unused_data:
                raise ValueError('invalid audit log payload')
        elif method == 'generic':
            decompressor = zlib.decompressobj()
            raw = decompressor.decompress(payload) + decompressor.flush()
            if not decompressor.eof or decompressor.unused_data:
                raise ValueError('invalid audit log payload')
        elif method == 'store':
            raw = payload
        else:
            raise ValueError(f'unknown audit log method: {method!r}')
    except zlib.error as error:
        raise ValueError('invalid audit log payload') from error
    if _hash_bytes(raw) != record['expanded_events_hash']:
        raise ValueError('expanded events hash mismatch')
    if not raw:
        events = []
    else:
        events = [json.loads(line) for line in raw.decode('utf-8').split('\n')]
    if len(events) != record['event_count']:
        raise ValueError('audit log event count mismatch')
    return events


def compression_report(events, registry=None, dictionary=None):
    """Sizes under each method, for the generic-compression comparison
    (design 6.1): whether a dictionary earns its place in the external
    log is an engineering measurement, independent of world semantics.
    """
    events = list(events)
    report = {'events': len(events),
              'expanded_bytes': len(expanded_bytes(events)),
              'expanded_events_hash': expanded_events_hash(events)}
    for method in METHODS:
        record = compress_events(events, registry, dictionary,
                                 executor_version='measure', method=method)
        report[method] = len(base64.b64decode(record['payload']))
    return report


def intervention(kind, detail):
    """One intervention record (design 6.6): what kind of outside
    intervention happened, and the intervening input by hash -- gate
    answers, mechanism-flag changes, quasi-parameter changes. The
    detail itself stays with the gate log / run record; the
    conditions document fixes that it happened and what was given."""
    return {'kind': kind, 'detail_hash': digest(detail)}


def conditions_document(*, initial_state_hash, executor_version,
                        vocabulary_operations, vocabulary_catalog,
                        generator_version, exploration_budget,
                        background, rng_seed, rng_stream_hash,
                        interventions=(), event_schema_version,
                        dictionary_hash, classifier_version):
    """The experiment conditions of design 6.1 as a canonical dict.

    background is a dict of the background sector's condition: its
    level and the versions of its demand / supply / acceptance rules.
    interventions is a sequence of intervention() records.
    """
    return {
        'initial_state_hash': initial_state_hash,
        'executor_version': executor_version,
        'vocabulary': {'operations': vocabulary_operations,
                       'catalog': vocabulary_catalog},
        'generator': {'version': generator_version,
                      'exploration_budget': exploration_budget},
        'background': dict(background),
        'rng': {'seed': rng_seed, 'stream_hash': rng_stream_hash},
        'interventions': [dict(entry) for entry in interventions],
        'observation': {'event_schema_version': event_schema_version,
                        'dictionary_hash': dictionary_hash,
                        'classifier_version': classifier_version},
    }


def seal_conditions(document):
    sealed = dict(document)
    sealed['conditions_hash'] = digest(document)
    return sealed


def verify_conditions(sealed):
    body = {key: value for key, value in sealed.items()
            if key != 'conditions_hash'}
    return sealed.get('conditions_hash') == digest(body)


def write_conditions(root, sealed):
    """Write the sealed conditions into a run directory. Immutable:
    an existing conditions file is never overwritten."""
    if not verify_conditions(sealed):
        raise ValueError('conditions document fails its own seal')
    target = Path(root) / CONDITIONS_NAME
    with target.open('x', encoding='utf-8') as f:
        f.write(_canonical(sealed) + '\n')
    return target


def load_conditions(root):
    data = json.loads((Path(root) / CONDITIONS_NAME).read_text(encoding='utf-8'))
    if not verify_conditions(data):
        raise ValueError('experiment conditions hash mismatch')
    return data
