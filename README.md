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
