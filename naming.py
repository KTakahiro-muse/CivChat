"""Naming parameters: a per-region table that emergence can rewrite, corrected by local family/social norms.
CIVCHAT_NAMING_LEGACY=1 restores the old fixed weights (no table, no norm correction)."""
import os
import ordinary_innovation
DEFAULT={'kin':.6,'fashion':.4,'faith':2.5}  # parent's name bonus, per-exposure weight, faith-name weight (x commitment)
LIMITS={'kin':(0,2),'fashion':(0,1.2),'faith':(.5,5),'inherit':(.3,1),'coin':(0,.6),'drift':(0,1),'house':(0,.5)}
NEW={'coin':.3,'drift':.5,'house':.15,'surname_rule':'inherit'}  # used only when naming_rules is on (docs/decisions/naming-rules.md)
RULES=('inherit','lineage','patronym')

def legacy():return os.environ.get('CIVCHAT_NAMING_LEGACY')=='1'

def table(w,region,lib):
    return w.setdefault('naming',{}).setdefault(region,dict(DEFAULT,inherit=lib['inherit']))

def params(w,region,lib,parents):
    """dict(kin,fashion,faith,inherit) for one birth: region table + norm bias (family->kin, social->fashion)."""
    if legacy():return dict(DEFAULT,inherit=lib['inherit'])
    import naming_rules
    t=dict(NEW,**table(w,region,lib)) if naming_rules.on(w) else dict(table(w,region,lib));ids=[k for k in parents if k in w['actors']]
    if ids:
        t['kin']=max(0,t['kin']+3*ordinary_innovation.norm_bias(w,ids[0],'family'))
        t['fashion']=max(0,t['fashion']*(1+3*ordinary_innovation.norm_bias(w,ids[0],'social')))
    return t

def adjust(w,region,field,value,lib):
    """Emergence hook (op adjust_naming): shift a region's table entry within limits; returns the change."""
    t=table(w,region,lib);lo,hi=LIMITS[field];before=t.get(field,NEW.get(field));t[field]=round(max(lo,min(hi,before+value)),6)
    return abs(t[field]-before)

def set_rule(w,region,rule,lib):
    """Emergence hook (op set_naming_rule): switch a region's surname rule; returns 1 if it changed."""
    t=table(w,region,lib);changed=t.get('surname_rule','inherit')!=rule;t['surname_rule']=rule;return 1.0 if changed else 0
