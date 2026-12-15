# CivChat v5.8

未来採掘文明の季節単位エージェントベース・シミュレーション。外部LLM不要。創発時のみ上位モデルまたは人間の回答が必要。

Python 3.10以上。起動方法と進行手順は [START_PROMPT.txt](START_PROMPT.txt)、残課題は [ISSUES.md](ISSUES.md)。

```bash
python run.py status
python run.py advance --start year0 --out trial --schedule on:3,off:4,on:3
python -m unittest discover -v
```

`run_year0/` は初期セーブ、`run/` は以前の第10年末セーブ。新しい実験は独立分岐で行う。

GitHub版では第10年末セーブを `history_parts/` に圧縮分割して格納。初回 `run.py` はチェックサム検証後に自動復元する。手動なら `python restore_history.py`。
