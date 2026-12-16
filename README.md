# CivChat v6.0.3

未来採掘文明の季節単位エージェントベース・シミュレーション。外部LLM不要。創発時のみ上位モデルまたは人間の回答が必要。

Python 3.10以上。起動方法と進行手順は [START_PROMPT.txt](START_PROMPT.txt)、残課題は [ISSUES.md](ISSUES.md)。

```bash
python run.py status
python run.py advance --start year0 --out trial --schedule on:3,off:4,on:3
python -m unittest discover -v
```

**正史は未確定。** `run_year0/` は共通の初期条件、`run/` は以前の第10年末の試験分岐。すべてのシミュレーション結果は検証用であり、最新のセーブも正史ではない。利用者が明示的に指定するまで正史に採用しない。新しい実験は独立分岐で行い、エンジン改修後は第0年から再実行できる。

GitHub版では第10年末セーブを `history_parts/` に圧縮分割して格納。初回 `run.py` はチェックサム検証後に自動復元する。手動なら `python restore_history.py`。

第0年からの新規分岐は v6.0（適応的保留）が既定で有効（run.py の実装どおり）。以前のセーブは旧エンジンの挙動を維持する。改修後に続けたい場合は年境界で `--run 既存セーブ --out 新分岐 --upgrade-v60` を指定する。v5.9 を新規の独立分岐で有効化する場合は `--upgrade-v59`、旧版対照は第0年から `--legacy-v59` / `--legacy-v58`。現象一覧は `python run.py phenomena --run trial`。

## Cumulative emergence

新規 v6 世界の累積創発・機構カタログ・年末一括処理については [docs/cumulative-emergence.md](docs/cumulative-emergence.md) を参照。

## Checkpoint storage

新規チェックポイントの世界状態・感情履歴と創発時点のスナップショットは、
内容で境界を決めた可逆圧縮チャンクに分割される。SHA-256 が同じチャンクは
実験内で一度だけ保存し、各スナップショットの `*.json.chunks` が順序と
全体のチェックサムを保持する。親チェックポイントを復元する必要はない。
従来の非圧縮 JSON と単体 gzip も読み込み可能。

分岐時は最新チェックポイントおよび全 origin が参照する不変チャンクだけを
ハードリンクで共有する（別ファイルシステム等ではコピー）。元の分岐を
削除しても独立して再開できる。イベント SQLite は独立コピーまたは既存の
CoW コピー。パッケージには参照先チャンクを同梱する。

既存実験を変換する場合は実験を停止して以下を実行する。

```bash
python run.py dedup --run trial --dry-run
python run.py dedup --run trial
python run.py compact-events --run trial
python run.py status --run trial
```

スナップショット移行は展開後の全バイトを比較してから非圧縮・gzip ファイルを
取り除く。中断後は再実行可能。旧 `compact` コマンドも利用できる。
イベントはバージョン付きの辞書圧縮 BLOB または従来の TEXT を混在可能とし、
イベント検索・人生ログからは透過的にアクセスする。`compact-events` は
別の SQLite ファイルを作り、全行の論理ハッシュ、セグメント、整合性を検証
してから置き換える。外部 SQL から BLOB を直接 JSON として読めない場合は
`event_codec.decode` を利用する。

圧縮・ハッシュ検証には CPU 時間がかかる。チャンクは追記専用で、失敗した
書き込みの未参照チャンクを自動削除しない。物理状態とレポートは従来の形式を維持する。

## Runtime history indexes

新規イベントにはセグメント単位の人物別 ID 索引が自動作成される。
旧イベントも、停止中の実験に対して次のコマンドを実行すると索引を追加できる。

```bash
python run.py index-events --run trial
```

イベント本文・順序・セグメントの親子関係は変更しない。索引のないセグメントは
従来検索にフォールバックする。感情の時点・期間検索は人物別の時系列順に二分探索し、
創発規則は既存の関係索引を利用して候補を限定する。乱数の順序を変えないため、
動的条件の評価順は維持する。

新しい origin manifest は requests と period のバイト範囲を持つ。年次回答の検証は
全チャンク・全体の SHA-256 を照合するが、世界履歴の JSON オブジェクト全体を
復元せず、必要なフィールドのみを復元する。旧 manifest と完全な origin 閲覧は
従来どおり復元する。物理の確定済み分岐差分は再利用し、チャンクの圧縮・保存は
有界並列化する（`CIVCHAT_CHUNK_WORKERS`、既定値4）。

### Optional resident creation-gate session

For a single exclusively owned branch with an existing `plan.json`, run
`python run.py session --run PATH`. Send one JSON object per stdin line:
`{"command":"resume"}`, `{"command":"batch-propose","data":{...}}`,
`{"command":"batch-answer","data":{...}}`, `{"command":"review","data":{...}}`
or `{"command":"status"}`. The data objects use the same format as the
corresponding existing CLI input files. Each operation ends with a
`session_result` JSON line (season/status messages may precede it). No
SQLite transaction is held while waiting for input. All existing checkpoint
publication and origin validation rules still apply. A failed operation
terminates the session; reopen from LATEST. Do not run another writer against
the same branch. EOF releases the resident world. The world is reloaded
before each resume, but retained between creation and review operations.

The origin verification cache is local to one creation gate. It reuses a
previously fully verified projection only if the compressed bytes of every
referenced chunk still hash identically; missing or changed chunks cannot
bypass validation. This does not change the on-disk format or origin digest.
While waiting for input, the session retains the loaded world in memory.

For frozen annual-input performance regression tests, see
`tools/replay_gate_benchmark.py --help` (disposable fork, checked against each
reference checkpoint and ordered event payload; `--reload` provides the
per-command reload baseline).

Storage compatibility and the proposed next-generation archive design:
[versioned storage and runtime policy](docs/decisions/versioned-storage-runtime.md).

Optional v2 creation-origin archive (new independent branch only):
  python run.py advance --run OLD --out NEW --origin-format v2 --years 1
V2 authenticates the requested fields against the origin root in the checkpoint
and skips unrelated blob reads at the creation gate. Use
  python run.py audit-origins --run NEW
for full origin integrity verification.
Existing historical origin IDs and ordinary checkpoints remain unchanged.

Experimental functional cultural dependencies (independent branch):
  python run.py advance --run OLD --out NEW --functional-culture --origin-format v2 --years 1
See [functional cultural dependencies](docs/functional-culture.md).

### 歴史資料の共有と分析

イベントの可逆圧縮JSONLと解釈用JSONLを基本セットとして共有する。
SQLiteは検索用の追加形式、再開用チェックポイントは別の成果物とする。
記録の時点・由来、訂正の扱い、文明内部の状態と外部観測を分離する方針は
[歴史データの共有と解釈の設計方針](docs/decisions/history-sharing.md) を参照。

### 自然法則・認識の比較実験（試験的）

独立分岐で `--mortality-law fixed:60 --law-knowledge observed` を指定すると、
固定寿命と局所的な死亡年齢観測を有効化できる。
`--law-credit-response` は認識を融資判断に接続する比較用オプション。
[自然法則・認識の実験仕様](docs/decisions/world-law-experiments.md) を参照。

### 比較実験の再現性と保存検証

共通前史、外部創発の停止・再開、感情伝染、SF無効化、契約期間の比較、
実際の成果物を条件とする創発の依存を独立分岐で扱う。
`seal-experiment` / `verify-experiment` は復元に必要なファイルのハッシュと
SQLiteのコミット系列を検査する。
[比較実験の制御・検証と機能的依存](docs/decisions/experiment-reliability.md) を参照。

Experimental political history (opt-in): [design, controls and event interpretation](docs/political-history.md).

Negotiated diplomacy and observation-independent history: [design and experimental controls](docs/negotiated-diplomacy-observation.md).

Experimental conditional history: [probabilistic reconstruction and unknown opportunities](docs/conditional-history.md).

Experimental opaque causal opportunities: [execution and provenance](docs/causal-opportunities.md).

Experimental opaque phenomenon dynamics: [persistence and causal ancestry](docs/opaque-dynamics.md).

Experimental bounded historical refinement: [design, commands and validation](docs/bounded-historical-refinement.md).

Experimental authoritative demographic cohorts: [population, conditional identity and comparison results](docs/demographic-cohorts.md).

Experimental conserved cohort migration: [model, bidirectional identity and validation](docs/cohort-migration.md).

Experimental relational emergence: [persistent relationships as entities](docs/relational-emergence.md).

Experimental structural evolution: [design and controls](docs/structural-evolution.md).

### 開発ブランチの統合方針

開発PRの最終的なマージ先は `main` とする。依存する未マージPRを
基点にする場合は中間PRのマージとmainへの統合を区別し、最後に統合PRを
作成する。統合後は最新mainに対するコミットの祖先関係と機能の存在を確認する。
実験機能は本体に取り込まれても、明記されたオプトイン条件を維持する。

可逆イベントアーカイブの `events.sqlite` のSQLビューはホット行のみを返す。
冷却済みブロックは [アーカイブ仕様](docs/decisions/lossless-event-archive.md)
に従い、共有・分岐時には参照ブロックも含める。
単独SQLiteで全履歴を分析する場合は `export-events` を使う。

### 地域物資台帳・人口動態の比較実験（試験的）

人口コホートと独立した詳細主体数で動く物資台帳を `--material-economy`
で有効化し、生産・消費・在庫・物流・食料不足から出生・死亡・移住を
計算する。貨幣・既存の詳細経済とは別の物資単位である。
[仕様・実験結果](docs/authoritative-material-economy.md) と
[イベント解釈JSONL](docs/material_economy_event_schema.jsonl) を参照。
