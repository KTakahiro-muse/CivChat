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
