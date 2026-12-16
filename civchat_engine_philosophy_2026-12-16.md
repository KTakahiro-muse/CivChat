# CivChat のエンジンはどういう思想に基づいているか

一次資料（README、manifest.json、docs/ の仕様書、docs/decisions/ の決定記録26件全件）から抽出。柱ごとに「主張／根拠／実装への現れ」を記す。各柱の末尾に、その思想が文書に明示されているか、文書群から読み取れるにとどまるかを区別した。

---

## 柱1. 歴史は書き換えない ― 記録の完全性と検証可能性が、性能や利便性に優先する

**主張**
- すべての実行結果は検証用の試験分岐であり、「正史」は利用者が明示的に指定するまで存在しない。最新のセーブも自動では正史に昇格しない。
- 原記録（イベント）は意味の薄いものも含めて落とさず・集約せずに残す。圧縮や索引は可逆でなければならない。訂正が必要な場合も過去を書き換えず、根拠を持つ別レコードとして積む。
- 保存形式の変更や高速化は、歴史の喪失や意味のずれと引き換えにしてはならない。

**根拠**
- README.md: 「**正史は未確定。** …すべてのシミュレーション結果は検証用であり、最新のセーブも正史ではない。利用者が明示的に指定するまで正史に採用しない」
- manifest.json `history_policy`: `canon_status: "unestablished"`, `canonical_save: null`, `all_simulation_runs: "experimental"`, `promotion: "explicit_user_designation_only"`
- docs/decisions/history-sharing.md「記録と文明の設計思想」: 「**原記録を消さない。** 歴史的な意味や重要性の低い行為も残す。圧縮、重複排除、索引は可逆にし、意味的な集約は別の研究用出力とする。訂正も根拠を持つ別記録にし、過去のセーブやイベントIDを書き換えない」
- docs/decisions/lossless-event-archive.md: "The event journal is primarily an observer archive… Do not drop or aggregate original event payloads; their order, identity and provenance are valuable independently of future simulation state."
- docs/decisions/versioned-storage-runtime.md: "Never transparently rewrite the original save." / "No speed target can justify history loss or semantic drift."
- docs/decisions/experiment-reliability.md: `seal-experiment` / `verify-experiment` が復元に必要なファイルの SHA-256 と SQLite のコミット系列を検査する。「保存データの完全性は研究結果の妥当性を保証しない」と限界も明記。

**実装への現れ**
- チェックポイントは内容アドレス型の可逆圧縮チャンク（SHA-256 で重複排除）＋イベント SQLite の追記専用ジャーナル。
- 創発の起源（origin）は発生時の世界スナップショットとハッシュで凍結され、年次回答の検証時に全チャンクを照合する（cumulative-emergence.md、README「Checkpoint storage」）。
- 個人史は日記として保存されず、時点つきイベントと感情記録から読み取り専用で再構成される（decisions/life-timeline-readonly.md: `run.py life` はチェックポイントと events.sqlite を `mode=ro` で開き、決してコミットしない）。history-sharing.md「観測時点を保存する。最終状態の年齢・資産・所属・信仰を過去年代に遡及して適用しない」。

**明示の度合い**: 明示。history-sharing.md には「記録と文明の設計思想」という節そのものがあり、正史未確定は README と manifest の両方に宣言されている。

---

## 柱2. 意味を自動で断定しない ― 未解釈のまま作用させ、解釈は外部のゲートに委ねる

**主張**
- エンジンは出来事を記録し数値的に作用させるが、その「意味」（名前、理由、因果の物語）は自動では決めない。
- 同時発生や時間的先行は因果の証明ではない。因果（実行規則による依存）と解釈（住民の主観、LLM の説明）は別々に記録する。
- 解釈は後付けの観測行為であり、世界の状態や過去のイベントを変えない。

**根拠**
- docs/decisions/history-sharing.md: 「**因果と解釈を区別する。** 同時発生・時間的先行は因果関係の証明ではない。実行規則による依存、実際の採用・成否、住民の主観、LLMの説明は別々に記録する」「シミュレーションで計算される状態、実際に発生したイベント、外部観測者/LLMによる解釈の三つを混同しない。解釈用データは原則として実行状態には戻さない」
- docs/cumulative-emergence.md: "A pre-semantic phenomenon begins from locally observed evidence"（意味づけ前の現象が先に生じ、意味未確定でも数値的に作用する）。候補抽出では "No ideology, moral outcome or importance category is sampled."、汎用化について "No automatic semantic review or generalization is claimed."
- docs/opaque-dynamics.md: 「命名・仮説などは `opaque_phenomenon` として観測専用の解釈に保存する。同名の現象でも効果や親を変更しない」「減産が家計不足の唯一の原因とみなしてはいけない」「現象を発明・事業・文化と断定できない」
- docs/decisions/experiment-reliability.md: 「観測件数や系譜深度を歴史の複雑性・性能改善の代理変数とはしない」「新感情の名称や規範を恣意的に付与しない」
- docs/decisions/migrant-identity-fixed-before-constraints.md: 移住者の身元は制約（割当・閉鎖）より前に確定され、監査は抽選を再計算して照合する ― 記録の改竄（拒否レコードの削除）が監査を通らない設計。

**実装への現れ**
- 感情は出来事ごとに未解釈のまま記録され、別層の affect_state（7次元ベクトル）だけが行動に数値的に効く（感情記録自体は意味を持たない）。
- 創発への回答は「発生時に本人が知っていた情報」に限定され（凍結要求 frozen_request は後世の状態で置換しない、history-sharing.md）、選ばれなかった候補は「起こらなかった反実仮想」として保存される（cumulative-emergence.md）。
- `interpret` は部分的な意味の確定のみを行い、物理・過去イベントを変更しない。

**明示の度合い**: 明示。history-sharing.md の設計思想節と cumulative-emergence.md の記述に直接書かれている。

---

## 柱3. エンジンが社会を回し、知性は意味づけの要所だけを担う

**主張**
- シミュレーションは外部 LLM なしで自律的に回る。制度の設立・解散、規範の形成・伝播、現象の持続・消滅といった変化の大部分はエンジン内部の機構で進む。
- 上位モデル／人間が関与するのは、着想への意味づけ、因果規則への変換、年次レビュー、汎用化の判断という「意味」に関わるゲートだけであり、しかも自動承認はしない。
- 住民の認識（世界の法則についての仮説など）も、外部から正解を与えるのではなく、接触と観測を通じて主体の内部に生じさせる。誤った仮説も許容する。

**根拠**
- README.md: 「外部LLM不要。創発時のみ上位モデルまたは人間の回答が必要」
- docs/cumulative-emergence.md: `--phase off` は "disables external invention requests, not ordinary endogenous dynamics"（外部の着想要求を止めても内生的な動態は止まらない）。汎用化は年次パケットを見てレビュアーが機構を供給するもので、「失敗した観測も汎用化できる。規則は過程を符号化するのであって結果ではない」
- docs/decisions/world-law-experiments.md: 認識モード `observed` では「真の法則を渡さず」接触相手の死亡年齢の観測だけから仮説を持たせる。「誤った仮説も許容する」「追加のLLM呼び出しはない」。経済への接続についても「これは唯一の合理的な行動を定義するものではなく、比較可能な行動仮説」「社会的選択の結果を先回りして埋め込まない」
- docs/decisions/experiment-reliability.md: `--phase off` は「外部着想要求の停止。既存規則、通常の発明、社会現象、年次の内部処理を残す」と定義。

**実装への現れ**
- ゲートは creation / implementation / annual_review の3つに限定され（manifest.json `gates`）、年次レビューは自動承認されない運用が前提。
- 創発の機会は全活動主体に独立してあり、天才は倍率にすぎない（cumulative-emergence.md: "Genius is a multiplier, not a prerequisite or quota."）― 知性は特定の天才や外部モデルに集中させず、世界の側に分散させる。
- 命名・結婚などの文化パラメータは地域ごとの表として世界内部に置かれ、創発の操作で書き換わり得る（decisions/naming-as-culture.md、marriage-as-culture.md）― 文化はエンジンの固定定数ではなく、世界の内側の変数。

**明示の度合い**: 役割分担そのものは明示（README、cumulative-emergence.md）。「認識は内部に生じさせる」という形は world-law-experiments.md に明示があるが、これを全体の思想として束ねる宣言文はなく、その部分は読み取り。

---

## 柱4. 社会の実在は、宣言や観測ではなく実績で決まる

**主張**
- 制度・人口・由来といったものは、宣言されたから、あるいは観測されたから存在するのではない。実際の移転・接触・所有・出生死亡の実績を通じてだけ成立し、変化する。
- 観測はシミュレーションの解像度ではない。観測対象を増減しても世界は変わらない。逆に、計算主体の数を変えることは「見え方」ではなくモデルそのものの変更として扱う。
- エンジンが都合よく世界を補充・調整することはしない。人口減少のような不都合も、世界内の機構で処理する。

**根拠**
- docs/negotiated-diplomacy-observation.md: "Observation is not simulation resolution" ― 観測人口と観測粒度は射影であり、「changing it does not instantiate people, consume time or money, change politics, or create/remove world events」。外交でも "no virtual stock is created to fulfill a promise"（約束を果たすための仮想在庫は作らない）、合意の不達は実績として記録される。
- docs/decisions/no-adult-replenishment.md: "Population decline is to be handled by mechanisms inside the world, not by an engine refill."
- docs/decisions/population-from-tracked-births-deaths.md: 世界人口は固定の出生・死亡率ではなく、追跡対象コホートの実際の出生・死亡から動く。「the world population was unrelated to any person's birth or death, so nothing in the cohort could move it」という問題設定から閉ループ化した。
- docs/decisions/experiment-reliability.md（物品依存）: 「旧物品の由来を題名から推測しない」― 依存条件は当事者が実際に所有・購入・借用した物品でのみ判定する。
- docs/decisions/prehistory-warmup.md: 前史ウォームアップで引き継ぐのは制度と規範だけ。「個人の生活史・資産・年齢を十年ぶん進めるものではない」― 個人史は実績なしに捏造しない。

**実装への現れ**
- 制度は会員・会費・口座・給付・投票・清算の実績があって存続し、実績がなければ解散・分裂する。
- 外交の合意は実際の在庫・経路容量・政府現金の範囲でしか履行されず、部分履行・不達がそのままイベントになる。
- 信念や知識の伝播も実際の接触を経由する（world-law-experiments.md の observed 認識、cumulative-emergence.md の親から子への信念継承は「actual parental beliefs」に限る）。

**明示の度合い**: 読み取れるが、単一の宣言としては明示がない。個別の決定記録（no-adult-replenishment、negotiated-diplomacy-observation、population-from-tracked-births-deaths 等）の判断理由を束ねるとこの形になる、というのが正確な位置づけ。

---

## 柱5. パラメータは較正済みの真理ではなく仮説 ― 主張は実測の範囲を超えない

**主張**
- 確率・係数・閾値は「設計上の仮定であって経験的に較正された値ではない」ことが繰り返し明記され、暫定値として扱われる。
- 効果の主張は多 seed の実測と静的な経路説明に支えられた範囲に限る。測れなかった・効かなかったことは、そのまま記録して主張しない。
- 分析のために文明を誘導しない。創発の件数や系譜の深さそのものを成功とみなさない。

**根拠**
- docs/decisions/food-shortfall-to-births-deaths.md: "Coefficients (1.5 and 2) are design assumptions, not calibrated."、minor-mortality.md: "the hazards are round numbers between modern and strongly pre-industrial rates, not calibrated."
- docs/cumulative-emergence.md: 選択方針は "an experimental selection policy, not a calibrated human creativity model"、感情概念の確率は "experimental parameters, not empirical estimates"、現象の確率とベクトルは "model assumptions, not empirically calibrated"。
- docs/decisions/experiment-reliability.md（性能監査）: 高密度試験で現象更新が速くなっても「初期世界を含む全体の速度向上は主張しない」。等価性のハッシュ一致を判定条件にし、改善が確認できない試験結果も表に残す。
- docs/decisions/decision_experiment-precheck-and-integrator.md: 実験前の3点確認 ―「静的読解で答えられるなら走らせるな」「小さな差（数%）の主張には10+ seeds と静的な経路説明が必要」。
- docs/decisions/history-sharing.md: 「**分析のために文明を誘導しない。** 重要事件だけでなく失敗、些細な活動、偶然、対立も史料とする。創発数や系譜深度の増加をそれ自体で成功としない」
- docs/decisions/universal-travel.md: 13 seeds で有意でない差を「likely noise, not a travel effect」と切り捨て、効果の測り方自体を構造指標に変えている。

**実装への現れ**
- 決定記録のほぼ全件に「Basis（実測）」「Revisit if（見直し条件）」「Out of scope」が付き、数値の出所と限界が決定と一緒に保存される。
- 新規世界の既定セット変更（new-world-run-defaults.md）でも、束全体としての差しか測れていない項目は「cause not investigated」と明記される。

**明示の度合い**: 個別の明示は多数ある（各決定記録の較正否定と実測条件）。ただし「実験主義」として一文にまとめた宣言はなく、柱としての形は読み取り。

---

## 要約

CivChat のエンジンは、「意味を決めるのは世界の外、世界を回すのは内側」という分担のもとで、発生した出来事を未解釈のまま・改竄不能な形で記録し続け、制度や人口のような社会の実在は宣言や観測ではなく実際の移転と接触の実績でのみ成立させる、検証のための実験装置として設計されている。その全パラメータは較正済みの真理ではなく仮説として明示され、主張は多 seed の実測が支える範囲に抑えられる。
