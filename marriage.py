"""Marriage parameters: a per-region table that emergence can rewrite, corrected by local family norms.
CIVCHAT_MARRIAGE_LEGACY=1 restores the old fixed rule (trust>=.45, rate .08)."""
import os
import ordinary_innovation
DEFAULT={'trust':.35,'rate':.08}
LIMITS={'trust':(.2,.6),'rate':(.02,.2)}
LEGACY={'trust':.45,'rate':.08}

def legacy():return os.environ.get('CIVCHAT_MARRIAGE_LEGACY')=='1'

def table(w,region):
    return w.setdefault('marriage',{}).setdefault(region,dict(DEFAULT))

def params(w,a):
    """(trust threshold, yearly rate) for one single person: region table + family-norm bias (+-.12)."""
    if legacy():return LEGACY['trust'],LEGACY['rate']
    t=table(w,a['market']);bias=ordinary_innovation.norm_bias(w,a['id'],'family')
    return t['trust']-.5*bias,t['rate']*(1+3*bias)

def adjust(w,region,field,value):
    """Emergence hook (op adjust_marriage): shift a region's table entry within limits; returns the change."""
    t=table(w,region);lo,hi=LIMITS[field];before=t[field];t[field]=round(max(lo,min(hi,before+value)),6)
    return abs(t[field]-before)
