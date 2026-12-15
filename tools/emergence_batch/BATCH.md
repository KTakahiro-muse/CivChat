# 創発要請のまとめ処理メモ(第0→1年の実験結果つき)

## 仕組み(実測)
- 年内に出た要請(約22件/年)は全部「年末の期限(deadline)」まで保留され、年末ゲートで1件ずつ順に出る。要請の中身は発生時点の凍結スナップショットで、先の回答に左右されない。回答の効果は次の季から。
- だから「まとめ」と「個別」で世界の入力は同一。違いは回答者の側だけ(読み方、文脈、コスト)。
- 同一シード・同一初期条件で、ゲートに出る最初の要請のbatch IDも一致(決定的)。

## まとめ手順(1年あたり3手)
1. `advance --start year0 --out RUN --years 1 --phase on`(または resume)で年末ゲートまで進める。
2. `python tools/emergence_batch/dump_requests.py RUN > req.txt` で全件を1回で読む(約38KB/年)。同一人物の複数件・同地域の関係を見て、規則の型が偏らないよう answers.json を1回で書く。
3. `python tools/emergence_batch/batch_answer.py RUN answers.json` で answer→規則JSON→implement を一括実行(失敗時はその件で停止、直して再実行で続きから)。その後 `status` で annual_review ゲートを確認(承認は人が判断)。
- 実行は python tools/emergence_batch/... (cwdは自動でリポジトリ直下)。規則JSONの書式は evolution_rules/ の既存例(mode: group/record/aid/lab/ritual/habit/trial/tool/contract/loan/credit_sale)。

## 規則の事前チェック(2年実験で判明)
- implement で初めて拒否される条件がある。answer は先に通ってしまうので、tools/emergence_batch/batch_answer.py が投入前に全規則を検証する(innovation_runtime.validate、group の mutual_aid/research_pool は dues>=1、cents/hours は整数)。
- lab は採掘許可者(dump の mining=true)のみ。所持金0の主体は cents=0 にする。
- 同一主体は毎期再要請される。dump の knowledge/objects に前回の着想名が出るので、重複を避ける。
- 2年実験(独立2体): まとめ=約3分/12呼び出し、個別=約5分/62呼び出し、第2年末の世界はほぼ同等。結果は exp2/ にある。
