"""まとめて投入。使い方: python batch_answer.py RUN answers.json  (どこから実行しても可)
answers.json = {"<要請ID>": {"answer":{name,idea,circumstances}, "rule":{...規則JSON}}, ...}
要請を順に answer→規則ファイル書き込み→implement。失敗したらそこで停止(直して再実行すれば続きから)。出力は最小。"""
import os,sys;ROOT=os.path.abspath(os.path.join(os.path.dirname(__file__),'..','..'));sys.path.insert(0,ROOT);os.chdir(ROOT)
import sys,json,subprocess
from pathlib import Path
run=str(Path(sys.argv[1]).resolve());A=json.load(open(sys.argv[2]))
sys.path.insert(0,'.')
import innovation_runtime as ir
for rid,x in A.items():  # 投入前に全規則を検証(answer後に落ちるのを防ぐ)。schema 2 / .py は対象外
    r=x['rule']
    if r.get('schema')==2:continue
    try:ir.validate(r)
    except Exception as e:sys.exit(f'invalid rule {rid}: {e!r}')
    if r['mode']=='group' and r['kind'] in ('mutual_aid','research_pool') and r.get('dues',0)==0:sys.exit(f'{rid}: mutual_aid/research_pool は dues>=1 が必要')
    if r['mode']=='lab' and not isinstance(x['answer'],dict):sys.exit(f'{rid}: bad answer')
def sh(*a):return subprocess.run(['python','run.py',*a],capture_output=True,text=True)
n=0
while True:
    d=json.loads(sh('status','--run',run,'--full').stdout);req=d.get('request')
    if not req:break
    rid=req['subject']['id']
    if rid not in A:sys.exit(f'no answer for {rid}')
    f=Path(run)/'_ans.json';f.write_text(json.dumps(dict(batch=req['batch'],innovation=A[rid]['answer']),ensure_ascii=False))
    r=sh('answer','--run',run,'--file',str(f))
    if r.returncode:sys.exit(f'answer failed {rid}: {r.stderr[-400:]}')
    (Path(d['rules_directory'])/('i_'+rid.replace(':','_')+'.json')).write_text(json.dumps(A[rid]['rule'],ensure_ascii=False))
    r=sh('implement','--run',run,'--innovation',rid)
    if r.returncode:sys.exit(f'implement failed {rid}: {r.stderr[-400:]}')
    n+=1
print('done',n)
