# 創発ゲートの一括処理

1. `python run.py advance --start year0 --out RUN --years 1 --phase on`
   （既存計画なら `python run.py resume --run RUN`）。
2. `python tools/emergence_batch/dump_requests.py RUN > requests.jsonl`
3. 全件の回答を JSON オブジェクトとして作成し、
   `python run.py batch-answer --run RUN --file answers.json` を実行する。
   旧ラッパー `python tools/emergence_batch/batch_answer.py RUN answers.json` も使用可能。
4. `python run.py status --run RUN` で年次レビューを確認する。

回答は ID ごとに `answer` と `rule`、`answer` と `record_only`、
または `defer` を指定する。全件を検証し、単一チェックポイントに保存する。
失敗時は途中の回答を公開せず、修正した全件で再実行する。
従来の固定22件/年は新規世界の標準ではない。新しい仕組みの詳細は
[累積創発](../../docs/cumulative-emergence.md)。

新規の累積創発世界では、段階的な抽選方式が標準です。dump_requests.py の
`stage: propose` の要請について、まず3候補を生成し、IDをキーとする配列を
`run.py batch-propose --run RUN --file candidates.json` で確定します。
再度 dump_requests.py を実行すると `stage: compile` と
`selected_candidate` が得られます。選ばれた候補のみを上記の回答形式で
実装し、選択された文言は変更しません。既存のセーブ・従来型対照群では
従来の手順を使用します。詳細は [累積創発](../../docs/cumulative-emergence.md)。
