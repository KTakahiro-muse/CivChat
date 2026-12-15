"""Naming parameters: a per-region table that emergence can rewrite, corrected by local family/social norms.
CIVCHAT_NAMING_LEGACY=1 restores the old fixed weights (no table, no norm correction)."""
import os
import ordinary_innovation
DEFAULT={'kin':.6,'fashion':.4,'faith':2.5}  # parent's name bonus, per-exposure weight, faith-name weight (x commitment)
LIMITS={'kin':(0,2),'fashion':(0,1.2),'faith':(.5,5),'inherit':(.3,1)}

def legacy():return os.environ.get('CIVCHAT_NAMING_LEGACY')=='1'

def table(w,region,lib):
    return w.setdefault('naming',{}).setdefault(region,dict(DEFAULT,inherit=lib['inherit']))

def params(w,region,lib,parents):
    """dict(kin,fashion,faith,inherit) for one birth: region table + norm bias (family->kin, social->fashion)."""
    if legacy():return dict(DEFAULT,inherit=lib['inherit'])
    t=dict(table(w,region,lib));ids=[k for k in parents if k in w['actors']]
    if ids:
        t['kin']=max(0,t['kin']+3*ordinary_innovation.norm_bias(w,ids[0],'family'))
        t['fashion']=max(0,t['fashion']*(1+3*ordinary_innovation.norm_bias(w,ids[0],'social')))
    return t

def adjust(w,region,field,value,lib):
    """Emergence hook (op adjust_naming): shift a region's table entry within limits; returns the change."""
    t=table(w,region,lib);lo,hi=LIMITS[field];before=t[field];t[field]=round(max(lo,min(hi,before+value)),6)
    return abs(t[field]-before)
