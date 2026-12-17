"""Export a portable checkpoint without binaries."""
import sys,json,zipfile,re
from pathlib import Path
root=Path(sys.argv[1] if len(sys.argv)>1 else 'run')
latest=(root/'LATEST').read_text().strip()
if not re.fullmatch(r'season-[0-9]+(?:-[0-9a-f]+)?',latest):raise ValueError('unexpected save name')
folder=root/latest
from checkpoint_storage import read_bytes
w=json.loads(read_bytes(folder/'world.json'))
with zipfile.ZipFile(root.parent/(root.name+'-'+latest+'.zip'),'w',zipfile.ZIP_DEFLATED) as z:
    z.write(root/'LATEST','run/LATEST')
    import origin_archive
    if (root/origin_archive.POLICY).is_file():z.write(root/origin_archive.POLICY,'run/'+origin_archive.POLICY)
    for f in folder.rglob('*'):
        if f.is_file():z.write(f,'run/'+str(f.relative_to(root)))
    from chunk_storage import referenced
    for f in referenced(root,latest):
        z.write(f,'run/'+str(f.relative_to(root)),compress_type=zipfile.ZIP_STORED)
    import chunk_storage
    for key in chunk_storage.referenced_keys(root,latest):
        if chunk_storage.is_packed(root,key):
            # Materialize packed chunks back to loose files in the export,
            # so the zip keeps the portable 1-chunk-1-file layout.
            z.writestr('run/chunks/'+key,chunk_storage.blob_bytes(root,key),compress_type=zipfile.ZIP_STORED)
    if (root/'origins').is_dir():
        for f in (root/'origins').rglob('*'):
            if f.is_file():z.write(f,'run/'+str(f.relative_to(root)))
    if (root/'events.sqlite').is_file():z.write(root/'events.sqlite','run/events.sqlite')
    import event_archive
    for f in event_archive.files(root):z.write(f,'run/'+str(f.relative_to(root)),compress_type=zipfile.ZIP_STORED)
    z.writestr('run/choices.json',json.dumps(w['choices'],ensure_ascii=False))
print('period',w['period'],'year',w['year'],'quarter',w['quarter'])
