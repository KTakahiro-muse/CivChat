# CivChat v5.9

未来採掘文明の季節単位エージェントベース・シミュレーション。外部LLM不要。創発時のみ上位モデルまたは人間の回答が必要。

Python 3.10以上。起動方法と進行手順は [START_PROMPT.txt](START_PROMPT.txt)、残課題は [ISSUES.md](ISSUES.md)。

```bash
python run.py status
python run.py advance --start year0 --out trial --schedule on:3,off:4,on:3
python -m unittest discover -v
```

**正史は未確定。** `run_year0/` は共通の初期条件、`run/` は以前の第10年末の試験分岐。すべてのシミュレーション結果は検証用であり、最新のセーブも正史ではない。利用者が明示的に指定するまで正史に採用しない。新しい実験は独立分岐で行い、エンジン改修後は第0年から再実行できる。

GitHub版では第10年末セーブを `history_parts/` に圧縮分割して格納。初回 `run.py` はチェックサム検証後に自動復元する。手動なら `python restore_history.py`。

第0年からの新規分岐は v5.9。有効化済みセーブ以外は旧規則を維持し、既存セーブのアップグレードは独立分岐に対して `--upgrade-v59` を指定する。再比較には `--legacy-v58`。現象一覧は `python run.py phenomena --run trial`。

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

圧縮・ハッシュ検証には CPU 時間がかかる。保存済みイベントの個人別全履歴検索は
解凍の影響で遅くなることがある。チャンクは追記専用で、失敗した書き込みの
未参照チャンクを自動削除しない。物理状態とレポートは従来の形式を維持する。
