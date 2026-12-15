"""Opt-in at build time; verified Python fallback if unavailable."""
import ctypes,os,random,sys
from pathlib import Path
def _load():
    if os.environ.get('CIVCHAT_NATIVE_RNG')=='0':return None
    name='native_rng.dylib' if sys.platform=='darwin' else 'native_rng.so'
    try:
        f=ctypes.CDLL(str(Path(__file__).with_name(name))).civchat_first_random
        f.argtypes=[ctypes.c_char_p];f.restype=ctypes.c_double
        for x in (0,1,2**32,2**64,2**96,2**128-1,0xabcdef01234567890123456789abcdef):
            if f(x.to_bytes(16,'big'))!=random.Random(x).random():return None
        return f
    except (OSError,AttributeError):return None
FIRST=_load()
