"""Regional occupation mix and finance spread for background adults (init_v2).

Legacy behaviour (cloning one of the 36 seeded people) stays for saves without
w['init_v2'] and when CIVCHAT_LEGACY_INIT=1. Weights are design assumptions,
not calibrated data; the only anchor is that farming/herding dominates outside
the cities (see docs/decisions/background-occupation-mix.md).
"""
import math
import os

# region -> [(prototype actor id, weight, occupation override or None)]
MIX={
 'リュセ':[('S06',.18,None),('18',.14,None),('S04',.05,None),('I02',.08,None),('S01',.06,None),('S10',.06,None),
          ('I04',.10,None),('I01',.05,None),('17',.08,'農民'),('S07',.07,None),('08',.03,None),('05',.02,None),('02',.02,None),('S05',.02,None)],
 'ネルヴァ':[('17',.52,'農民'),('I03',.14,None),('S07',.08,None),('I04',.07,None),('I09',.08,None),('I01',.06,None),('I02',.05,None)],
 'オルシア':[('I05',.32,None),('17',.24,'農民'),('I06',.08,None),('S07',.05,None),('I04',.08,None),('I10',.05,None),('I01',.06,None),('19',.04,None),('S08',.04,None),('I08',.04,None)],
 '西海諸国':[('I07',.28,None),('I06',.12,None),('I08',.10,None),('20',.06,None),('S09',.06,None),('17',.10,'農民'),('S07',.10,None),('I04',.10,None),('S08',.02,None),('I02',.06,None)],
 '北境諸邦':[('17',.42,'農民'),('I09',.24,None),('I10',.10,None),('S07',.06,None),('I04',.06,None),('I01',.06,None),('I02',.06,None)],
 '南湾沿岸諸国':[('I05',.24,None),('17',.28,'農民'),('I11',.12,None),('I12',.10,None),('I10',.05,None),('I04',.06,None),('I07',.05,None),('I01',.05,None),('I02',.05,None)],
 '東方その他':[('17',.42,'農民'),('I13',.14,None),('I14',.14,None),('I10',.10,None),('I12',.08,None),('I04',.07,None),('I01',.05,None)],
}

def active(w):
    return bool(w.get('init_v2')) and not os.environ.get('CIVCHAT_LEGACY_INIT')

def pick(w,region,r):
    rows=MIX[region]
    row=rows[r.choices(range(len(rows)),weights=[x[1] for x in rows])[0]]
    return w['prototype_people'][row[0]],row[2]

def spread(fin,r):
    """Scale a template finance row: one income factor, wider asset/debt spread."""
    f=math.exp(r.gauss(0,.25));inc=fin['annual_receipts']*f
    out={'annual_receipts':round(inc),'annual_expenses':round(fin['annual_expenses']*f*math.exp(r.gauss(0,.05))),
         'other_assets':round(fin['other_assets']*math.exp(r.gauss(0,.6))),
         'liabilities':round(fin['liabilities']*math.exp(r.gauss(0,.5)))}
    out['cash']=max(10,round(inc*min(.5,.10*math.exp(r.gauss(0,.6)))))
    return out

# main id -> (spouse age, ages of minor children). From the 3.0 initial-world table;
# 01 is seeded by community.prepare, adult children (03, 07) already exist or stay outside the cohort.
CANON={'03':(55,[]),'06':(45,[15]),'07':(50,[]),'17':(32,[9,6,2]),'19':(36,[10,6])}
BIRTHS=(.12,.18,.22,.20,.15,.13)  # children ever born; only those under 18 are materialised

def add_spouses(w,new_adult,site_region,r):
    out=[]
    for k,(age,_) in CANON.items():
        a=w['actors'].get(k)
        if not a or not a.get('alive',True) or a.get('spouse'):continue
        s=new_adult(w,site_region(w,a['location']),r,entry_age=age);b=w['actors'][s]
        b.update(age=age,spouse=k,location=a['location']);a['spouse']=s;out.append(s)
    return out

def minor_ages(parent_age,r):
    """Ages (<18) of a couple's children, from sequential births starting at 20-28."""
    n=r.choices(range(len(BIRTHS)),weights=BIRTHS)[0];b=r.randint(20,28);out=[]
    for _ in range(n):
        if 0<=parent_age-b<18:out.append(parent_age-b)
        b+=r.randint(1,4)
    return out
