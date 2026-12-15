"""Checkpoint-local lossless emotion archive. Older inline saves still load."""
import hashlib
from fast_storage import dumps,loads
import checkpoint_storage as storage
KEY='$civchat_emotions_v1'
FILE='emotion_history.json'
def split(folder,w,*,compress=False,dedup=False,previous=None):
    if 'emotion_records' not in w:return w
    raw=dumps(w['emotion_records'])
    digest=hashlib.sha256(raw).hexdigest()
    if dedup:
        import chunk_storage
        chunk_storage.write(folder/FILE,raw,previous=previous/FILE if previous is not None else None,digest=digest)
    else:
        storage.write_bytes(folder/FILE,raw,compress=compress)
    state=w.copy()
    # Replace at the original position to preserve serialized logical key order.
    state['emotion_records']={KEY:digest}
    return state
def restore(folder,w):
    marker=w.get('emotion_records')
    if not isinstance(marker,dict) or set(marker)!={KEY}:return w
    raw=storage.read_bytes(folder/FILE)
    if hashlib.sha256(raw).hexdigest()!=marker[KEY]:
        raise ValueError('emotion archive checksum mismatch')
    history=loads(raw)
    if not isinstance(history,dict):raise ValueError('invalid emotion archive')
    from emotions import HistoryRows
    w['emotion_records']={k:HistoryRows(rows) for k,rows in history.items()}
    return w
