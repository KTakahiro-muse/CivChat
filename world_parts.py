"""Structural segmentation of a world state for checkpoint storage.

Yields byte parts whose concatenation is a JSON serialization of the state.
Containers whose serialized size reaches SPLIT are opened so that each entry
becomes its own part sequence; unchanged entries then produce identical chunk
sequences across checkpoints and are reused by the content-addressed store.
"""
from fast_storage import dumps

SPLIT = 256 * 1024


def parts(obj):
    raw = dumps(obj)
    if isinstance(obj, dict) and len(raw) >= SPLIT:
        yield b'{'
        for i, (k, v) in enumerate(obj.items()):
            if i:
                yield b','
            yield dumps(k) + b':'
            yield from parts(v)
        yield b'}'
    elif isinstance(obj, list) and len(raw) >= SPLIT:
        yield b'['
        for i, v in enumerate(obj):
            if i:
                yield b','
            yield from parts(v)
        yield b']'
    else:
        yield raw
