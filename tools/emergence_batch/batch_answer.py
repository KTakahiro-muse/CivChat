"""Compatibility wrapper for transactional batch-answer (one load/save)."""
import subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('usage: batch_answer.py RUN answers.json')
    raise SystemExit(subprocess.call([sys.executable,str(ROOT/'run.py'),'batch-answer',
        '--run',str(Path(sys.argv[1]).resolve()),'--file',str(Path(sys.argv[2]).resolve())]))
