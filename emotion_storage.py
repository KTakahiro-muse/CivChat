"""Checkpoint-local lossless emotion archive. Older inline saves still load."""
import hashlib
from fast_storage import dumps,loads
KEY='$civchat_emotions_v1'
FILE='emotion_history.json'
def split(folder,w):
    if 'emotion_records' not in w:return w
    raw=dumps(w['emotion_records'])
    (folder/FILE).write_bytes(raw)
    state=w.copy()
    # Replace at the original position to preserve serialized logical key order.
    state['emotion_records']={KEY:hashlib.sha256(raw).hexdigest()}
    return state
def restore(folder,w):
    marker=w.get('emotion_records')
    if not isinstance(marker,dict) or set(marker)!={KEY}:return w
    raw=(folder/FILE).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=marker[KEY]:
        raise ValueError('emotion archive checksum mismatch')
    history=loads(raw)
    if not isinstance(history,dict):raise ValueError('invalid emotion archive')
    w['emotion_records']=history
    return w
