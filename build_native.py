"""Optional native RNG build. Ordinary runs never need a compiler."""
import os,sys,shlex,subprocess,tempfile
from pathlib import Path
base=Path(__file__).resolve().parent
def build():
    if sys.platform=='win32':
        raise SystemExit('Windows: use the default Python fallback (no compiler needed).')
    name='native_rng.dylib' if sys.platform=='darwin' else 'native_rng.so'
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        target=Path(tmp)/name
        cmd=shlex.split(os.environ.get('CC','cc'))+['-O3','-std=c99','-fPIC','-dynamiclib' if sys.platform=='darwin' else '-shared',str(base/'native_rng.c'),'-o',str(target)]
        subprocess.run(cmd,check=True)
        # Verify the actual newly built library before replacing an existing one.
        import ctypes,random,hashlib
        fun=ctypes.CDLL(str(target)).civchat_first_random
        fun.argtypes=[ctypes.c_char_p];fun.restype=ctypes.c_double
        seeds=[0,1,2**32-1,2**32,2**64,2**96,2**128-1]
        seeds.extend(int.from_bytes(hashlib.sha256(str(i).encode()).digest()[:16],'big') for i in range(4096))
        if not all(fun(x.to_bytes(16,'big'))==random.Random(x).random() for x in seeds):
            raise RuntimeError('native RNG differs from Python; refusing to install')
        target.replace(base/name)
    print(f'validated and built {name}')
if __name__=='__main__':build()
