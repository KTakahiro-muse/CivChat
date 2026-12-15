"""Restore the unchanged year-10 checkpoint from repository archive parts."""
from pathlib import Path
import hashlib, zipfile, tempfile, shutil
BASE = Path(__file__).resolve().parent
EXPECTED = "02803f09ac54b176c1c503b079782119ac85a761956f27c3605050c24e089355"
def restore():
    if (BASE/'run'/'LATEST').is_file():return
    if (BASE/'run').exists():raise ValueError('existing run without LATEST; refusing to overwrite')
    parts=sorted((BASE/'history_parts').glob('part-*.bin'))
    if not parts:raise ValueError('history archive not found')
    with tempfile.TemporaryDirectory(dir=BASE) as t:
        temp=Path(t);archive=temp/'history.zip';h=hashlib.sha256()
        with archive.open('wb') as dst:
            for part in parts:
                data=part.read_bytes();dst.write(data);h.update(data)
        if h.hexdigest()!=EXPECTED:raise ValueError('history archive checksum mismatch')
        with zipfile.ZipFile(archive) as z:
            for path in z.namelist():
                if not path.startswith('run/') or '..' in Path(path).parts:raise ValueError('invalid archive path')
            z.extractall(temp)
        if not (temp/'run'/'LATEST').is_file():raise ValueError('invalid checkpoint archive')
        (temp/'run').rename(BASE/'run')
if __name__=='__main__':restore()
