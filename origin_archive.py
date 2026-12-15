"""Opt-in v2 origin archive: authenticated ordered field/chunk DAG.

The checkpoint's origin_snapshot pins the root. A projection authenticates
the manifest and the requested fields, not unrelated blobs. Full reads verify
every referenced chunk. This is deliberately separate from v1 checkpoints.
"""
import json
from pathlib import Path
import gzip
import chunk_storage as cs

FILE = 'world.fields.json'
POLICY = 'origin-format.json'
DOMAIN = b'CivChat origin fields v2\x00'


def encode(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':')).encode('utf-8')


def format_for(root):
    path=Path(root)/POLICY
    if not path.exists():
        return 1
    value=json.loads(path.read_bytes())
    if type(value) is not dict or set(value)!={'version'} or type(value['version']) is not int or value['version'] not in (1,2):
        raise ValueError('unknown origin write format')
    return value['version']


def configure(root,version):
    if type(version) is not int or version not in (1,2):
        raise ValueError('unknown origin write format')
    cs.atomic(Path(root)/POLICY,encode({'version':version}))
    cs.sync_dir(Path(root))


def root_hash(fields,requests):
    return cs.sha(DOMAIN+encode([fields,requests]))


def store(root,w,requests):
    """Persist each independently encoded field, without assembling whole JSON."""
    fields=[]
    def parts():
        for key,value in w.items():
            if not isinstance(key,str):
                raise ValueError('origin fields must have string keys')
            row=[key,0,[]]
            fields.append(row)
            raw=encode(value)
            row[1]=len(raw)
            for part in cs.chunks(raw):
                yield part
    # store_parts yields one key per submitted part; record it on the current
    # field before requesting the next part. Exhaustion waits for all writes.
    for key in cs.store_parts(root,parts()):
        fields[-1][2].append(key)
    return {'version':2,'root':root_hash(fields,requests),'fields':fields,'requests':requests}


def manifest(directory,expected):
    data=json.loads((Path(directory)/FILE).read_bytes())
    if type(data) is not dict or set(data)!={'version','root','fields','requests'} or type(data['version']) is not int or data['version']!=2:
        raise ValueError('invalid origin field manifest')
    fields=data['fields']
    if not isinstance(fields,list):
        raise ValueError('invalid origin fields')
    seen=set()
    for field in fields:
        if not isinstance(field,list) or len(field)!=3:
            raise ValueError('invalid origin field')
        key,length,keys=field
        if not isinstance(key,str) or key in seen or type(length) is not int or length<=0 or not isinstance(keys,list) or not keys:
            raise ValueError('invalid origin field metadata')
        if any(not isinstance(k,str) or not cs.HASH.fullmatch(k) for k in keys):
            raise ValueError('invalid origin field chunk')
        seen.add(key)
    requests=data['requests']
    if not isinstance(requests,list) or any(not isinstance(q,str) for q in requests) or len(set(requests))!=len(requests):
        raise ValueError('invalid origin request scope')
    if data['root']!=expected or root_hash(fields,requests)!=expected:
        raise ValueError('origin field root mismatch')
    return data


def keys(directory,expected):
    return [k for _,_,chunks in manifest(directory,expected)['fields'] for k in chunks]


def read(directory,expected,fields=None,*,verified=None,scope=None):
    directory=Path(directory)
    info=manifest(directory,expected)
    if scope is not None and info['requests']!=scope:raise ValueError('origin request scope mismatch')
    root=directory.parent.parent
    wanted=set(fields) if fields is not None else None
    selected=[f for f in info['fields'] if wanted is None or f[0] in wanted]
    cache_key=('origin-v2',str(directory.resolve()),expected,tuple(sorted(wanted)) if wanted is not None else None)
    if verified is not None and cache_key in verified:
        hashes,encoded=verified[cache_key]
        if all(cs.sha(cs.blob(root,k).read_bytes())==v for k,v in hashes.items()):
            return {k:json.loads(v) for k,v in encoded.items()}
        del verified[cache_key]
    out={};hashes={};encoded={}
    for name,length,keys in selected:
        raw=bytearray()
        for key in keys:
            compressed=cs.blob(root,key).read_bytes()
            if verified is not None:hashes[key]=cs.sha(compressed)
            part=gzip.decompress(compressed)
            if len(part)>cs.MAX or cs.sha(part)!=key:
                raise ValueError('origin field chunk checksum mismatch')
            raw.extend(part)
            if len(raw)>length:
                raise ValueError('origin field length mismatch')
        if len(raw)!=length:
            raise ValueError('origin field length mismatch')
        out[name]=json.loads(raw)
        if verified is not None:encoded[name]=bytes(raw)
    if wanted is not None and set(out)!=wanted:
        raise ValueError('missing origin field')
    if verified is not None:verified[cache_key]=(hashes,encoded)
    return out
