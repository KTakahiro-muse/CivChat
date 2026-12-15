"""Rule-based names: open-ended generation and uniqueness by rule (docs/decisions/naming-rules.md).
Off unless CIVCHAT_NAMING_RULES=1 or w['naming_rules']; CIVCHAT_NAMING_LEGACY=1 forces it off."""
import os,re
import naming
NUM='二三四五六七八九十'
def on(w):return not naming.legacy() and bool(w.get('naming_rules') or os.environ.get('CIVCHAT_NAMING_RULES')=='1')
def base(name):return re.sub('〔[^〕]*〕$','',name)
def parts(name):return base(name).split('・')
def ordinal(n):return NUM[n-2]+'世' if 2<=n<=10 else str(n)+'世'
def unique(name,used):
    """A name already taken gets a generation mark: ミラ・ヴァルド〔二世〕. Always terminates."""
    if name not in used:return name
    n=2
    while name+'〔'+ordinal(n)+'〕' in used:n+=1
    return name+'〔'+ordinal(n)+'〕'
# --- B: open-ended generation from the region's own phonology ---
MORA=re.compile('[ァ-ヶ][ャュョァィゥェォッー]*')
SUFFIX={'リュセ':'ヴァ','ネルヴァ':'ス','オルシア':'ネ','西海諸国':'ソン','北境諸邦':'ヴィク','南湾沿岸諸国':'ディ','東方その他':'ル'}
_M={}
def model(lib,region,kind):
    """Mora Markov model of the region's own given/family names: (starts, {prev: [next...]}, all)."""
    if (region,kind) not in _M:
        starts,trans,allm=[],{},[]
        for x in lib['regions'][region][kind]:
            m=MORA.findall(x);starts.append(m[0]);allm+=m
            for p,q in zip(m,m[1:]):trans.setdefault(p,[]).append(q)
        _M[(region,kind)]=(starts,trans,allm)
    return _M[(region,kind)]
def coin(lib,region,r,t,kind='given'):
    """A new name of 2-3 morae; era phonology t['phon'] (mora -> boost) tilts the choice."""
    starts,trans,allm=model(lib,region,kind);phon=t.get('phon',{})
    def pick(c):return r.choices(c,weights=[1+phon.get(m,0) for m in c])[0]
    for _ in range(3):
        m=[pick(starts)]
        for _ in range(r.choice((1,2,2))):m.append(pick(trans.get(m[-1]) or allm))
        name=''.join(m)
        if name not in lib['regions'][region][kind]:break
    return name
def surname(region,P,people):
    """Rule-derived surname, or None to use inherit/pool/lineage."""
    if P.get('surname_rule')=='patronym' and people:return parts(people[0]['name'])[0]+SUFFIX.get(region,'ソン')
    return None
