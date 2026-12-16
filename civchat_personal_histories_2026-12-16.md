# CivChat trial_off 個人史読み取り（2026-12-16）

対象: 試行分岐 `trial_off`（第0年から10年、period 40 到達、創発 off、年次レビュー off）。**正史未確定**の検証用分岐であり、本稿の内容は正史ではない。
読み取りは読み取り専用で行い、`trial_off` のファイルは変更していない。

## 冒頭の訂正と、記録の実在確認

当初の前提「創発 off のため名前や意味付けは存在しない」は**誤り**だった。創発 off で止まっているのは LLM が答える工程（候補提案・解釈・命名などのテキスト生成）だけであり、エンジン側の行為者状態は通常のシミュレーションとして生成・記録されていた。本稿は実記録の値だけから書く（記録に無い内面・動機の創作はしない）。

フィールド単位の確認結果（period 40 の world スナップショット、行為者 1,236 レコードで確認）:

**記録されていたもの**
- `name`（全 1,236 件）。イベント側にも `name_assigned` 864 件、`child_named` 819 件があり、命名はエンジン側で処理されていた
- `profile`（初期資料由来の人物テキスト。全件）
- `life.beliefs`（信念。本文＋ `confidence` / `source` / `stance` / `origin` つき。1107 件の行為者に存在）
- `life.values` / `life.needs`（価値・欲求の数値）、`life.memory`（period・相手・goal 種別つきの記憶記録）、`life.ties`（相手ごとの接触量）
- `mood`（気分値）、`dissatisfaction`（不満値）、`unmet`
- `identity`（culture / faith / commitment / 各種 exposure。1136 件）
- `preferences` / `skills` / `habits`（選好・技能・習慣の数値。全件）
- `knowledge`（知識項目ごとの `source` と取得 `period` つき）
- `memories`（period・activity・reward の列）
- `finances`（cash / annual_receipts / annual_expenses / other_assets / liabilities）
- イベントログ全 1,221,507 件（`events.sqlite`、period・kind・actor・peer つき JSON）

**記録されていなかったもの**
- LLM が書くはずだったテキスト（候補提案文、現象や仕組みへの解釈・命名）。現象（phenomena）は ID と数値ベクトルだけが記録され、名前や意味の文章は無い
- 発明・制度の固有名。発明は object ID（例: O0001341）と level / branch のみ、制度は `ordinary:40` のような ID と category（practice_network 等）のみ
- 性別フィールド。行為者レコードに sex / gender の項目自体が無い（profile の文章中に家族構成の記述があるのみ）
- 日記・手紙のような自由文の内面記録。beliefs は文化・経験由来の定型項目の集合であり、本人の言葉ではない

## データ構造（個人を辿る経路）

- `events.sqlite`: 全イベント 1,221,507 件。kind は 90 種（payment 381,562 件、activity 249,264 件、exchange 134,724 件が大半で、migration は 2 件のみ）。各 payload に actor / peer / period が入るため、行為者単位の時系列が再構成できる
- `season-000000-*/world.json`（period 0）と `season-000040-*/world.json`（period 40）: 行為者の全状態スナップショット。初期属性と 10 年末状態の対比が取れる
- period は 4 期 = 1 年（period 40 = 第 10 年末）。年齢は 10 年で +10 歳進む

## 選定（5 人）と、選べなかった軸

- (a) 移住: actor 20（全期間で migration はこの人物の 2 件のみ）→ フェイ・ロアン
- (b) 活動量: 個人では actor 02（採掘 73 件は個人 2 位、販売は個人 1 位 58 件）→ ミラ・セラン
- (c) 制度・発明: 発明は個人 1 位（4 件）が actor 01。制度設立は個人では全員 1 件ずつ（設立した個人 79 人）で突出した個人がいないため、他の軸（フェイの姉、結婚・出産の記録あり）と重なる 1 人 → エミル・ロアン（S09）
- (d) 初期住民で 10 年末まで生存: actor 01 → エリオ・ヴァルド（(c) と同一人物）
- (e) 期間中に生まれて成人: **該当者なし**。期間中の birth は 369 件あるが、成人（majority）に達した者は 0 件（10 年では年齢が届かない）。majority 236 件は全員が初期の子（initial_child 450 人）由来だった。代替として、初期の子として生まれ期間中に成人した N1061 → レオン・ヴァルドを採用した

なお、販売・発明の全体ランキング上位は個人ではなく組織（学習・技術会）が占める。例: リュセ・学習・技術会・N0905 は sale が actor として 101 件（peer 側を含め 121 件）、ネルヴァ・学習・技術会・N0866 は発明 4 件・license 15 件。組織は個人史の対象から外し、この注記に留める。

---

## 1. フェイ・ロアン（actor 20）— 10 年で唯一移住した旅商人

**初期（period 0）**: 33 歳、ロア港（西海諸国）居住、職業は旅商人。profile は「ロア港の下宿。姉エミルが船具店。商業徒弟出身。小口販路と船賃の節約、地図収集、旅の自由。相手の評判を確かめる」。現金 310、年収 1050 / 年支出 920。技能は trade 0.65、special は [trade, travel]、travel 選好 0.913 と高い。

**移動の記録（travel 28 件、migration 2 件）**:
- period 1〜31: ロア港→ミオ島の 2 日間の travel を 20 回繰り返す（period 1, 4, 6, 8, 11, 12, 15, 16, 17, 18, 19, 21, 22, 23, 24, 25, 26, 29, 30, 31）
- **period 32: migration。西海諸国→リュセ**（peer は 15）。全 1,221,507 イベント中、migration は本件と下記の計 2 件のみ
- period 33〜40: travel の起点がリュセ市に変わり、リュセ市→メイラ平野の 1 日間を 8 回
- **period 40: migration。リュセ→西海諸国**（peer は S09＝姉エミル・ロアン）。10 年の最終期に帰還し、period 40 スナップショットの location はロア港に戻っている

**取引**: sale の peer（買い手）として 14 回現れる。相手は姉 S09（period 10、skill_record を 156 cents）を含む。period 36 には research_report を 200 cents で購入（相手 S02）、period 40 にも research_report 200 cents（相手 06）。
制度面では institution_join 17 件 / institution_leave 14 件、institution_practice 27 件と出入りが多い。phenomenon_seed 7 件、criterion_adopted 6 件。

**10 年末（period 40）**: 43 歳、ロア港、旅商人のまま生存。現金 1369.6（初期 310 から増加）、年収・年支出は初期値のまま（1050 / 920）。mood 0.5 → 0.680。identity は culture=西海諸国、faith=無所属（commitment 0.707）。exposure は西海諸国 16.4 とリュセ 16.19 がほぼ並び、移住期間（period 32〜40）の滞在が数値に残っている。beliefs には西海諸国由来の 4 項目（出航前の家族との約束、海難扶助の会、港の多宗派・通訳、酒場の歌と航海日誌）に加え、リュセ滞在で得た項目（「practice:リュセ:travel」confidence 0.606、「日曜午後の散歩、安価な連載小説…」source=01）が混ざっている。knowledge は 1 件のみ（O000288、source=S04、period 40）。

## 2. エリオ・ヴァルド（actor 01）— 初期住民の物理学者、採掘と発明の中心

**初期（period 0）**: 43 歳、リュセ市、実験物理学者。profile は「市西の自宅。妻イルナと娘（12歳）。大学で物理学を学ぶ。測定の異常を再現したい。娘の学費を守りたい。チェスを好む。慎重、証拠を先に求める」。現金 420、年収 1600 / 年支出 1360。research 技能 0.65。

**家族**: period 1 に子 minor:1 の命名イベント（child_named、名前はレオン・ヴァルド、faith=聖環教団）と initial_child（相手 S01＝妻イルナ）が記録される。この子が後の N1061（第 4 節）。

**活動の時系列**:
- 採掘（mining）77 件は全行為者 1 位。period 1〜40 のほぼ全期に 1〜3 件ずつ途切れなく続く
- evidence_read 73 件、plan_investment 40 件、research_funding 19 件、mining_training 15 件（period 5〜8 と 30〜40 に集中）
- **発明 4 件は個人 1 位で、1 本の系譜をなす**: period 7 に level 1（O0001341、branch=output）→ period 15 に level 2（O0004438、parent=O0001341）→ period 25 に level 3（O0008553）→ period 36 に level 4（O0013439）
- license 11 件。うち period 25 と period 36 の 2 件は、自分の発明 O0008553 / O0013439 を息子 N1061 へ 100 cents でライセンスした記録

**10 年末**: 53 歳、リュセ市、生存。現金 4032.99（初期 420 の約 9.6 倍）。research 技能は 0.65 → 1.0（上限到達）、work 0.7 → 0.793。`genius: true`（genius_domain=work）のフラグが立つ。knowledge は 114 件に増え、その大半が「秒距離試験」の取得/実現記録で、伝達元（source）として妻 S01 が繰り返し現れるほか、period 36・38 には息子 N1061 から伝わった記録もある。mood 0.5 → 0.756。life の現在の goal は expression、actions の累積は curiosity 17 / expression 16。ties は S01 が 51 で突出し、次いで N1061 が 15。

## 3. ミラ・セラン（actor 02）— 採掘と販売を両輪にした技師

**初期（period 0）**: 26 歳、リュセ市、技師。profile は「駅前の借家で妹カヤと同居。技師学校出身、工房勤務。製図を評価されたい。独立資金を貯める。音楽が好き。実務的で誇大な説明に慎重」。現金 180、年収 1100 / 年支出 950。

**活動の時系列**:
- 採掘 73 件（全体 2 位、01 とほぼ同型の分布で period 1〜40 に継続）
- create_object 101 件、evidence_read 69 件、plan_investment 40 件、research_funding 21 件
- **販売 58 件は個人 1 位**。period 別では前半は期あたり 1〜2 件だが、後半に増え period 37 に 5 件、period 40 に 4 件と末期に最も活発
- **発明 3 件**: period 12 に level 2（O0003095、parent は 01 の level 1 = O0001341）→ period 25 に level 3（O0008489）→ period 37 に level 4（O0013767）。01 が period 7 に生んだ根（O0001341）から枝分かれした系譜であり、01 自身の系譜と並行して伸びている

**10 年末**: 36 歳、リュセ市、技師のまま生存。配偶者なし。現金 2459.53（初期 180 の約 13.7 倍で、profile の「独立資金を貯める」に沿う形で現金が積み上がっている。ただし独立したという記録は無い）。mood 0.5 → 0.734。

## 4. レオン・ヴァルド（actor N1061）— 子として始まり、期間中に成人した

**出自**: actor 01 と S01 の子（minor:1）。period 1 に命名（レオン・ヴァルド）。children レコードでは school 6、identity は culture=リュセ、faith=聖環教団。父 01 の profile が記す「娘（12歳）」と年齢の進み方（period 24 に 18 歳で成人）から、開始時点で 12 歳前後だったと整合する（子供レコード自体に開始時年齢の明記は無い）。

**成人**: **period 24 に adult_entry（リュセ、18 歳）と majority が記録され、職業は「仕立て」**、school 6。成人直後の period 25 から単独の行為者としてイベントに現れる。

**成人後の活動（period 25〜40）**:
- evidence_read 5 件（対象は O0000001 など初期の object、focus は replicate / apply）
- plan_investment 14 件と、成人後のほぼ全期に継続する
- 父 01 から発明のライセンスを 2 回受ける（period 25 に O0008553、period 36 に O0013439、各 100 cents）
- research_funding を actor 09 へ 3 回（period 33 に 261 cents、period 38・39 に各 254 cents）
- sale は売り手 2 件（period 32 に 18 へ skill_record 50 cents、period 37 に 02 へ同 50 cents）、買い手として 4 件
- knowledge 15 件のうち大半の source が父 01 と母 S01 で、家族内での知識伝達として記録されている

**10 年末**: 22 歳、リュセ市、仕立て、生存。現金 149.39、年収 338 / 年支出 293 と、5 人の中で最も小さい家計。learn 技能 0.862 が突出して高い。beliefs 6 項目のうち 1 項目「疲れた働き手が短い休息を申し出ることを責めない」は source が `mechanism:rest_request_norm` で、両親の世代の beliefs には無い経路（仕組み由来）で入っている。ties は父 01 が 15、母 S01 が 8。life の goal は curiosity。

## 5. エミル・ロアン（actor S09）— 制度を 1 つ立てた船具店主、フェイの姉

**初期（period 0）**: 39 歳、ロア港、船具店員兼経営者。profile は「弟20とは別居。船具店、在庫回転と取引の信用」。現金 460、年収 1250 / 年支出 1060。actor 20（フェイ・ロアン）の姉で、20 の profile 側にも「姉エミルが船具店」と相互に記録がある。

**出来事の時系列**:
- **period 4: institution_founded**。制度 `ordinary:40`、category は practice_network。個人による制度設立は 79 人が 1 件ずつで、本件もその 1 件（2 件以上設立した個人はおらず、複数設立は組織のみ）
- period 8: **marriage**（相手 N0181）。period 40 の spouse 欄も N0181
- period 8〜24: 自分の object O0001994（skill_record）を 156 cents で繰り返し販売（相手は N0838、N0164、そして period 10 には弟フェイ＝20）。売り手 4 件、買い手として 6 件
- **period 12: birth**（相手 N0181、子 minor:547）
- period 40: 弟フェイの帰還 migration（リュセ→西海諸国）の peer として現れる

**10 年末**: 49 歳、ロア港、生存。現金 2398.36（初期 460 から増加）。mood 0.5 → 0.572。

---

## 記録の限界（読み取れなかったこと）

- **活動の中身**: 件数の大半を占める activity（249,264 件）/ exchange（134,724 件）/ payment（381,562 件）は抽象的な kind で、個別の出来事として読める粒度ではない。個人史として追えたのは mining / sale / travel / invention 等の意味のある kind に限られる
- **物の正体**: sale や invention の対象は object ID のみで、カテゴリ（skill_record、research_report、equipment 等）以上の内容は記録が無い。発明が「何の発明か」は原理的に読み取れない
- **信念の出自**: beliefs は文化圏由来の定型文＋伝達元であり、本人の内面の吐露ではない。confidence の差は追えるが、「なぜそう思うようになったか」の物語は記録に無い
- **感情の時系列**: mood は初期（0.5）と period 40 の 2 点しか world スナップショットからは取れない。affect_state は period 40 時点のベクトルのみで、個人の感情の推移は再構成できなかった
- **家族関係の非対称**: 子の parents は記録されるが、親側レコードに子の ID 一覧は無く、家族の全体像はイベント側（initial_child / birth / majority）を突き合わせて初めて分かる
- **組織と個人の混在**: actor には person と organization が同居し、ランキングは組織が上位を占める。個人史を書くには type の切り分けが必須だった
- **期間中出生者のその後**: birth 369 件の子は全員が未成年のまま 10 年を終えており、「生まれて成人する」軌跡はこの分岐の時間幅では原理的に現れない
