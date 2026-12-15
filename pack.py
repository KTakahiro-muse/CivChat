"""Export a portable checkpoint without binaries."""
import sys,json,zipfile
from pathlib import Path
root=Path(sys.argv[1] if len(sys.argv)>1 else 'run')
latest=(root/'LATEST').read_text().strip()
if not latest.startswith('season-') or not latest[7:].isdigit():raise ValueError('unexpected save name')
folder=root/latest
w=json.loads((folder/'world.json').read_text())
with zipfile.ZipFile(root.parent/(root.name+'-'+latest+'.zip'),'w',zipfile.ZIP_DEFLATED) as z:
    z.write(root/'LATEST','run/LATEST')
    for f in folder.rglob('*'):
        if f.is_file():z.write(f,'run/'+str(f.relative_to(root)))
    z.writestr('run/choices.json',json.dumps(w['choices'],ensure_ascii=False))
print('period',w['period'],'year',w['year'],'quarter',w['quarter'])
