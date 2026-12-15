# エンジンの進化規則
上位モデルが自身の発案を実装する通常のPythonソース。未検証の提案本文をeval/execしない。
各 i_<period>_<actor>.py に self_test() -> True と、一つ以上の hook(w, physics, record, state, api, actor) を記述。
on_start は季初、before_actor / after_actor は主体ごと、on_end は季末の finish 直前。
state は永続化される当該創発専用の辞書。api は engine モジュール。
hook は必要なら physics を返す。返さなければ従来の physics を継続。
実装者は新しいデータ構造・行動・技術・習慣・制度・新たな因果を追加可能。hook では表せない場合は engine.py 他も変更可能。
導入・普及・失敗は着想から別にモデル化する。一人のアイデアの記録だけで世界全体を変更しない。
既存の確定セーブを書き換えない。対象の創発を再現するテストを加え、全テストと不変量を確認する。
python play.py implement --innovation <id> で検証・指紋記録。既存規則の改版は新規規則または明示的な移行を追加し、古い規則のファイルを無断で上書きしない。

比較実験で `--artifact-dependencies` を使用した場合、schema 2 の
`requires` と `artifact:<period>:<actor>` 条件を組み合わせ、親規則の存在と
本人がその成果物を保有することを区別できる。仕様と記録形式は
[比較実験の制御・検証と機能的依存](../docs/decisions/experiment-reliability.md) を参照。
