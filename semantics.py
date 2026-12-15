"""Field-level interpretations of existing events, people, norms and phenomena.
Interpretations are append-only claims, never replacements for causal records.
"""
from copy import deepcopy
def lookup(w,kind,key):
    if kind=='phenomenon':return w.get('phenomena',{}).get('items',{}).get(key)
    if kind=='latent_entity':return w.get('latent',{}).get('entities',{}).get(key)
    if kind=='latent_event':return next((v for v in w.get('latent',{}).get('events',[]) if v['id']==key),None)
    if kind=='norm':return w.get('ordinary_norms',{}).get(key)
    if kind=='criterion':return w.get('decision_structure',{}).get('definitions',{}).get(key)
    if kind=='innovation':return next((v for v in w.get('requests',[]) if v['id']==key),None)
    raise ValueError('unknown semantic kind')
def assign(w,kind,key,field,value,evidence):
    if lookup(w,kind,key) is None:raise ValueError('unknown source')
    if not isinstance(field,str) or not field.strip() or not isinstance(value,str) or not value.strip():raise ValueError('field/value required')
    if not isinstance(evidence,list) or any(not isinstance(x,str) or not x.strip() for x in evidence) or not evidence:raise ValueError('evidence references required')
    s=w.setdefault('semantic_fields',{});ident=kind+':'+key
    fields=s.setdefault(ident,{})
    if field in fields:raise ValueError('field already interpreted')
    fields[field]=dict(value=value,period=w['period'],evidence=deepcopy(evidence))
    return fields[field]
