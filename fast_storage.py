"""Lossless compact JSON, optional acceleration; standard library fallback."""
import json
try:
    import orjson
except ImportError:
    orjson=None

def dumps(obj, default=None):
    if orjson is not None:
        try:
            return orjson.dumps(obj, default=default)
        except (TypeError, ValueError, OverflowError):
            pass
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=default, allow_nan=False).encode("utf-8")

def loads(data):
    # stdlib preserves arbitrary precision integers (orjson may coerce them).
    return json.loads(data)
