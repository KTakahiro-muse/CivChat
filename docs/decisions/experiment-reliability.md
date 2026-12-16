# 比較実験の制御・検証と機能的依存 v1

対応 PR: #32
25年・10年・40年の実験で区別できなかった原因を、別の実験変数にする。
新設定は独立した `--out` で指定し、既存の履歴は書き換えない。
観測件数や系譜深度を歴史の複雑性・性能改善の代理変数とはしない。

## 共通の前史と実験条件

```sh
python run.py advance --start year0 --out common --warmup 10 \
  --phase off --annual-review off --stable-event-identity \
  --artifact-dependencies --prepare-only --years 15
python run.py advance --run common --out A2 --schedule on:5,off:5,on:5 \
  --checkpoint-each-year
python run.py advance --run common --out A4 --phase off --years 15 \
  --checkpoint-each-year
python run.py advance --run common --out C03 --affect-contagion 0.3 \
  --phase off --years 10 --checkpoint-each-year
python run.py advance --start year0 --out D --warmup 10 --sf-off \
  --phase off --annual-review off --stable-event-identity \
  --years 100 --checkpoint-each-year
```

- 前史は制度、規範などの移植である。個人の生活史・資産・年齢を十年ぶん進めるものではない。
- `--phase off`: 外部着想要求の停止。既存規則、通常の発明、社会現象、年次の内部処理を残す。
- `--annual-review off`: 外部年次レビューのゲートだけを停止。年次の報告・更新は残す。
- `--sf-off`: 採掘・装置研究・未来資源の実行を停止。初期世界にある採掘関連の文言や設定を消去しない。任意の外部Python規則を隔離するサンドボックスではない。
- `--affect-contagion 0|0.1|0.3`: 同所で成立した個人間接触における現在の感情ベクトルの直接伝達の確率上限。両方向を接触前の状態から計算し、受容性・信頼・葛藤、減衰・行動消費を考慮する。新感情の名称や規範を恣意的に付与しない。0は設定なしと同じ。
- `--prepare-only`: 年0の独立分岐を確定し計画を保存する。季節は進めない。
- `--checkpoint-each-year`: 外部ゲート・最終期に加えて4季ごとにコミットする。通常の実行はプロセスを維持。障害時は `resume` で直近の確定地点から継続する。旧計画の既定動作は変更なし。年境界の再ロードとの同値性は小規模実験で検証したが、任意のプラグインを含む全分岐について保証するものではない。

## ログ番号と乱数を分離

`--stable-event-identity` は、死亡・契約不履行・採掘改良・販売の `opportunity_key` をイベントの種類・参加者・対象と局所発生回数、季から生成する。
経験起源の現象の乱数とID、および死亡報告の伝達乱数をこのキーに接続する。イベントIDは原記録の参照用に残す。無関係なログ行の追加で現象の抽選結果が変わることを防ぐ。対象の出来事自体や順序が変化した場合、他の識別子が変化する場合、既存の履歴・外部LLM応答には同一性を仮定しない。旧セーブはフラグなしなら従来の抽選を維持する。

## 固定寿命と信用市場

```sh
python run.py advance --run common --out B3long --mortality-law fixed:60 \
  --law-knowledge observed --ordinary-credit-term 12 --years 10 --phase off
python run.py advance --run common --out B4long --mortality-law fixed:60 \
  --law-knowledge observed --ordinary-credit-term 12 --law-credit-response \
  --years 10 --phase off
```

契約期間は季単位（1–40）、指定なしは通常の物品契約2季、現金貸借3季。
12季は比較実験の操作変数であり、住民が自律的に12季の契約形態を発見したことにはならない。
その他の融資適格条件を満たしたものだけを `credit_horizon_counts` に集計する。
`eligible = nonperson + unknown + within + beyond`。`refused` は `beyond` の一部。
信用応答なし対照でも期間を指定すれば曝露を集計する。`beyond=0` の実験は寿命認識に基づく拒否の効果を検証できていない。
固定寿命を年0で導入すると初期年齢構成による死亡ショックが起きる。独立した出生からの履歴を持つ文明とは区別する。

## 物品に基づく依存

`--artifact-dependencies` を有効にすると、schema 2 の `produce` が実際に作成した物品に `produced_by` を、`create_object` に `innovation` を付与する。
旧物品の由来を題名から推測しない。`requires` は実装済み規則の依存関係、`artifact:<period>:<actor>` は当事者の実際の所有在庫・購入品・借用設備に存在する、該当発明由来の異なる物品ID数である。単なる `known_objects` は不十分。たとえば次の子規則は親の実装だけでは動かない。

```json
{
  "schema": 2,
  "requires": ["47:N0814"],
  "rules": [{
    "id": "practice_with_parent_artifact", "selector": "origin",
    "conditions": [{"field": "artifact:47:N0814", "op": ">=", "value": 1}],
    "effects": [{"op": "adjust_preference", "field": "learn", "value": 0.02}],
    "outcome": {"effect": 0, "minimum": 0.01}
  }]
}
```

試行時の根拠物品IDは `causal_outcome.dependency_artifacts`、条件不成立は成果指標 `artifact_blocked` に記録する。
物品はこの条件だけでは消費されない。利用権・共同施設・知識そのものに対する依存は未実装。成功の累積を性能向上とみなすには別の評価が必要である。

## 中断・保存・再開

実行中の書き換え・最適化はしない。対象分岐は一人の書き手に限定。
年次またはゲートの確定後に停止し、下の検証を行う。生の外部応答・未投入候補・コンパイル入力・評価入力等は `gate_inputs/` に凍結しておく。
エンジン内にすでに受理された回答は世界状態にも保存される。

```sh
python run.py seal-experiment --run A2 --code-revision "$(git rev-parse HEAD)"
python run.py verify-experiment --run A2
```

`experiment-manifest.json` は復元に必要な LATEST、対象チェックポイント、参照chunks、origins、規則、SQLite、計画、gate_inputsのファイル相対パス・サイズ・SHA-256、期、イベント末尾ID、指定コードリビジョンを保持する。SQLiteの整合性・可視コミット系列の連続性を検査し、通常のローダで再開状態を読めることを確認する。ハッシュ照合は明示的なバックアップ境界だけで実施する。

遠隔退避は manifest 本体と `files` に列挙された全ファイルを相対パスごとに転送し、空の `evolution_rules/` があれば作成しておく。コードは指定リビジョン（未コミット差分があれば差分も別途）を保存する。分割圧縮する場合も復元後に `verify-experiment` を実行する。移動元の削除は別媒体からの復元検証成功後。新しいコミット、圧縮形式変更、入力追加後は seal を作り直す。seal はバックアップへのコピー自体を実行しない。

共有用イベントJSONLと解釈JSONLは別途 [歴史データの共有と解釈](history-sharing.md) に従う。保存データの完全性は研究結果の妥当性を保証しない。

## 性能監査：現象更新の等価な計算削減

`phenomena.advance` の生存者集合（季内では死亡・出生が起きない更新区間）、
辞書参照、影響ベクトル正規化の除数を再利用する。加算・乱数の順序は変更しない。

| 対象 | 旧→新 CPU時間 | 判定 |
| --- | --- | --- |
| 26年末の実測保存状態から1季、3対 | 現象更新 0.851→0.613秒、全季9.746→9.576秒 | 全状態・イベント・乱数・報告のハッシュ一致（先行監査） |
| 今回の合成高密度試験（900現象、126,000所属、3対） | 現象更新0.363→0.294秒（−19.1%） | 全状態SHA-256一致（6回） |
| 年0からの創発なし・SFなし20季（1対、1000初期主体） | 全体50.74→54.99秒、現象更新1.737→1.798秒 | 574,342イベントと最終世界のSHA-256一致。速度改善は確認できず |

最後の試験は単一の対で別のテストも並行していた。高密度の更新に限った改善を採用し、初期世界を含む全体の速度向上は主張しない。保存・ロード方式の追加変更は長期監査で速度またはメモリの改善と完全な等価性が示されるまで採用しない。

再測定:

```sh
git show a623d42:phenomena.py > /tmp/phenomena-before.py
PYTHONHASHSEED=0 python tools/benchmark_phenomena_replay.py --baseline-file /tmp/phenomena-before.py
# 外部ゲートなしの確定した起点に対する実世界の反復リプレイ
PYTHONHASHSEED=0 python tools/benchmark_phenomena_replay.py \
  --baseline-file /tmp/phenomena-before.py --run D_START --seasons 20 --repeats 3
```
