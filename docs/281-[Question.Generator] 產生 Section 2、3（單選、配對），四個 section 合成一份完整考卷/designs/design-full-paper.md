# Design: 四個 section 合成一份完整考卷（格式 3.0）

**來源**：issue #281 的驗收條件（判級 `build`：寫 design、不寫 spec）。AC-1 到 AC-9 是 issue 的九條（照順序），AC-10 到 AC-13 是商業主管補的（3.0 格式先定案給 #282；Section 4 單獨打包的端到端測試；一個指令看結果；README 補「被 AI 審稿擋下怎麼辦」）。

**分兩張做**：這份 design 涵蓋完整考卷的格式與合成（#281 這一輪）。單選、配對的出題流程和 Section 2、3 的實際出題是 **#283**，下面任務清單有標。

**3.0 已可上傳**：網站從 #282（已合併）起收大版號 3，產出的完整考卷可以上傳；上傳前先打開預覽頁聽一遍。單一 section 的題組維持 2.2，一個字都不動，照樣能上傳。
（原設計：3.0 是草案、只在本機產出、#282 合併前不得上傳；#282 合併後改。）

## 內容

### 檔案

```
results/out/exams/<exam-id>/set.json     完整考卷（3.0）
results/out/exams/<exam-id>/audio.mp3    一段連續的錄音
results/exams/<exam-id>/                 合成的工作資料夾（exam.json、audio/、preview.html）
```

`<exam-id>` 預設是 8 位數字（不會 0 開頭），由各段題組的 id 照段序雜湊算出（`exam_id_of`，`src/exam.py`）：同樣幾段永遠同一個編號，換掉任何一段就換編號；`--id` 可以自己指定。完整考卷的 `set_id` 就是這個編號，放在 `exams/` 底下，不會和單獨題組的成品撞名。原本的題組資料夾只讀不寫。
（原設計：`<exam-id>` 等於 Section 1 題組的 id，例如 `s1-tour-0002`；#287 改。）

### set.json 3.0：最上層

| 欄位 | 型別 | 說明 |
| --- | --- | --- |
| `schema_version`、`schema_minor` | 整數 | `3`、`0`。讀的一方只比大版號；`schema_minor` 在 schema 裡是下限（≥0），不認得的欄位略過 |
| `set_id` | 字串 | 完整考卷的 id（預設 8 位數字，見上；原設計＝Section 1 題組的 id，#287 改） |
| `title` | 字串 | 各段標題用 ` · ` 串起來，後面帶考卷編號，例如 `Tour Booking Form · Roman Concrete (48213907)`；`--title` 可以整個換掉（2026-11-24 改：原本的 `IELTS Listening Test (Sections 1, 4)` 每份都一樣，老師分不出來；#287 再加編號：同主題的題組標題一樣，加編號每份才一定不同） |
| `question_count` | 整數 | 各段題數的總和（兩段時 20，四段時 40） |
| `sections` | 陣列 | 照 `ielts_section` 由小到大，1 到 4 段，見下 |
| `timing` | 物件 | 整段錄音的一條時間軸：`set_id`、`total_seconds`、`events[]` |
| `audio` | 物件 | 和 2.2 一樣：`file`（`audio.mp3`）、`bytes`、`sha256`、`seconds` |
| `ai_review_verdict` | `pass`／`needs_human` | 每一段的 `provenance.ai_review.verdict` 都是 `pass` 才是 `pass` |

`timing.events[]` 和 2.2 同樣的欄位（`type`：announce／pause／turn，`id`、`start`、`end`、`questions`、`seconds`、`group`），多一個 `section`（整數，這個事件屬於哪一段）。**id 加段落前綴**：`s1-intro`、`s1-pause1`、`s1-t1`、`s4-t5`、`s4-check`。`questions` 是全卷題號（`[31, 40]`）。時間是整段錄音裡的秒數。最後一個事件是全卷結尾的播報 `exam-end`（沒有 `section`）。

### sections[]：每一段

| 欄位 | 說明 |
| --- | --- |
| `ielts_section` | 1–4 |
| `source_set_id` | 這一段來自哪個題組（例如 `s4-roman-0002`） |
| `topic`、`title` | 那個題組的主題和標題 |
| `first_question`、`last_question` | 這一段的全卷題號範圍（整數，Section 4 是 31、40） |
| `paper` | `{"blocks": [...]}`，見下 |
| `answers` | 和 2.2 的 `answers` 同一個形狀（含 `cast`），題號換成全卷題號 |
| `transcript` | 和 2.2 同一個形狀；`turns[].id` 與 `evidence[].turn` 加前綴（`s4-t5`），和 `timing` 的 turn 事件一一對應；只給老師看 |
| `provenance` | 那個題組原本的 `provenance` 原樣（各段自己的審稿結論、示警、AI 發現），題號換成全卷題號 |

### 題號

- 全卷唯一：`q01`–`q40`。**每段的題號照它在完整考卷的位置**：Section n 從 `(n-1)×10+1` 開始（10 取自考試設定的 `question_count`）。只有兩段時 Section 4 仍是 31–40，不接續成 11–20。
- 理由：和真的考試、播報一致；之後 #283 補上 Section 2、3 只要重跑合成，Section 4 的題號（和已經存下來的作答）不會變，程式也不用改。代價：不滿四段時題號不連續，**讀的一方要用 `first_question`／`last_question` 和 `question_id`，不能假設題號從 1 連續到 `question_count`**。
- 一起改號的地方：題目卷的空格、`answers`、`transcript.evidence`、`provenance.warnings`、`provenance.ai_review.findings` 的 `question_id`，備註與示警文字裡的 `qNN`，時間軸停頓的 `questions`，播報念的題號。

### paper.blocks：三種區塊

```json
{"type": "form", "form": { …2.2 的整個 paper（type: form_table、rows…），只有空格題號換過… }}

{"type": "choice", "instruction": "Choose the correct letter, A, B or C.",
 "questions": [{"question_id": "q11", "stem": "The museum first opened in",
                "options": [{"key": "A", "text": "1920."}, {"key": "B", "text": "1935."}, {"key": "C", "text": "1950."}]}]}

{"type": "matching", "instruction": "What does the guide say about each room? Choose FIVE answers from the box and write the correct letter, A-G, next to questions 16-20.",
 "options": [{"key": "A", "text": "closed for repairs"}, {"key": "B", "text": "free entry"}, …],
 "items": [{"question_id": "q16", "text": "Map Room"}, …]}
```

- `choice`：每題剛好 3 個選項，`key` 是 A、B、C。
- `matching`：`options` 至少比 `items` 多 2 個，`key` 是單一大寫字母、不重複；一個選項最多用一次。
- 一段可以有多個區塊（Section 2、3 是 `choice` 5 題 ＋ `matching` 5 題），題號照區塊順序遞增。
- 題組資料夾裡，`paper.json` 是 `form_table` 時合成會包成一個 `form` 區塊；`paper.json` 自己有 `blocks`（#283 的 Section 2、3）就直接用。

### 單選、配對的答案

沿用現有的答案格式，一題一筆：

```json
{"question_id": "q11", "field_id": "opening_year", "answer": "B", "accepted": [],
 "type": "choice", "trap": "distractor", "answer_policy": "letter"}
```

`type` 是 `choice` 或 `matching`；`answer` 是選項的字母；`accepted` 是空陣列；新的比對規則 `letter`：只比字母，大小寫和前後空白不算（`" b "` 算對）。`wrong_value`、`note` 照舊可有可無。

### 合成的做法

`python -m src exam <題組資料夾>… [--id <exam-id>] [--title …] [--open]`

1. 每個題組資料夾用現有的打包檢查（`prepare_bundle`）讀出它的 2.2 內容：驗證、錄音要是最新，AI 審稿擋下的不能合。section 取自題組的骨架，不能重複；照 section 排序。
2. 錄音：`speech/mixed/make_exam.py` 在同一個程式裡依序替每一段排版面（沿用 `make_audio.py` 的排法和錄音快取），每段傳入 `first_question` 和那一段自己的看題秒數（Section 1 是 20 秒，和它單獨錄音時一樣；Section 4 是設定檔的 30 秒），段和段之間空 2 秒，接成一段，最後轉一次 mp3。時間軸直接算出來，不是事後拼接。講話的片段命中快取就不重念，只有題號變了的播報句要重念。**例外**：在 #271 改快取鍵值（`0c4d099`）之前錄的題組（`s1-tour-0002` 就是），舊片段的鍵值對不上，直接跑 `exam` 時那一段會整段重念（Section 1 約 20 分鐘），聲音也可能和現有的單獨錄音不同；要沿用現有錄音，先照 README〈沿用舊題組的錄音〉把舊片段照新鍵值複製一份（讀題組的逐字稿和聲音列出每一段 → 用舊算法 `sha1([engine, 聲音 id, ref, kind, 文字])` 找到舊檔 → 在 `speech/mixed/slice_cache/` 複製成新鍵值的檔名）。這次實際合成的那一份就是這樣做的（38 段）。#271 之後錄的題組不受影響。
3. 內容：把每段的題號位移、id 加前綴，組成 3.0 的 `set.json`；寫出前檢查（區塊規則、題號唯一、逐字稿和時間軸對得上）。
4. 寫出 `results/out/exams/<exam-id>/` 和預覽頁 `results/exams/<exam-id>/preview.html`（播放器、各段題目卷、答案、逐字稿）；`--open` 直接打開。

換另一個 Section 1 題組：把指令裡的 Section 1 題組資料夾換掉即可，考卷編號跟著變。

### 播報

- Section 1（兩人對話，中間停下來看題）：`timeline.build` 加 `first_question`（預設 1，單獨題組的輸出不變）。
- 其他段（整場不中斷）：「Section 4. You will hear a lecture about …」→「First you have some time to look at questions 31 to 40.」（這句這次新增，單獨的 Section 4 題組也有）→ 看題 → 「Now listen carefully and answer questions 31 to 40.」→ 演講 → 「That is the end of Section 4. You now have 30 seconds to check your answers.」→ 檢查。
- 全卷最後多一句「That is the end of the listening test.」。不做全卷開頭的總說明。

### 給 #282 用的欄位

- 判斷是不是完整考卷：`schema_version === 3`（單一 section 的 2.x 沒有 `sections`）。網站的 `/admin/sets/<set_id>`（例如 `/admin/sets/48213907`）用最上層 `set_id` 找到它，再照 `sections[]` 列出各段。（原設計的例子是 `/admin/sets/s1-tour-0002`，#287 改。）
- 畫題目卷：逐段讀 `paper.blocks[]`，依 `type` 分三種畫法；`form` 區塊裡的 `form` 就是現有 2.2 的 `paper`，現有的畫法可以直接用。
- 作答與批改：題目的鍵是 `question_id`（全卷唯一）；答案在 `sections[].answers.answers[]`，照 `answer_policy` 比對，新增 `letter`。
- 播放與跳段：`timing.events[]` 的 `section` 和 `id` 前綴；每段的起點是 `id` 為 `s<n>-intro` 的事件。
- 老師審稿：`sections[].transcript`（不能給考生）、`sections[].provenance`、最上層 `ai_review_verdict`。
- 上傳檢查：`audio` 的雜湊與大小；`timing` 的 turn 事件 id 要和各段 `transcript.turns[].id` 合起來一一對應。
- 正式規格：`schema/exam.schema.json`；樣本：`tests/test_exam.py` 的四段樣本（Section 2、3 含 `choice`、`matching`）。

### 這次不做

單選、配對的出題流程與 Section 2、3 實際出題（#283）；三人選角；把 `build` 和 `build_monologue` 重構成一個；網站的修改（#282）；notebook 的介面；上傳 3.0。

## 任務

- [x] T1：這份 design（3.0 格式、給 #282 的欄位）
  - 驗證：#282 照這份和 `schema/exam.schema.json` 就能實作
  - 對應：AC-10
- [x] T2：合成指令 `exam` ＋ `speech/mixed/make_exam.py`；`timeline.build` 加 `first_question`
  - 影響：`src/exam.py`（新）、`src/cli.py`、`src/paths.py`、`speech/mixed/make_exam.py`（新）、`speech/mixed/make_audio.py`、`speech/common/timeline.py`、`src/providers/speech/{mixed,script_runner}.py`、`src/steps/speak.py`
  - 驗證：`tests/test_exam.py`（多段合成、題號位移、id 前綴、不滿四段、換 Section 1 題組）；`tests/test_section1_unchanged.py`、`tests/test_mixed_audio.py` 不改就通過
  - 對應：AC-4、AC-6、AC-7
- [x] T3：播報（各段看題前一句、題號照全卷位置、全卷結尾）
  - 影響：`speech/common/timeline.py`、`speech/mixed/make_exam.py`
  - 驗證：`tests/test_exam.py`、`tests/test_section4.py`
  - 對應：AC-4
- [x] T4：修 `s4-roman-0002` 第 3 題，AI 審稿重跑
  - 影響：`content/topics/roman-concrete.json`；題組在 `results/`（不進版控）
  - 驗證：`review-report.md` 對第 3 題沒有 warn 以上的發現
  - 對應：AC-9
- [x] T5：3.0 的 schema、`letter` 比對規則
  - 影響：`schema/exam.schema.json`（新）、`src/core/answer.py`
  - 驗證：`tests/test_exam.py`（真的合成結果過 schema；壞掉的被擋）、`tests/test_marking.py`
  - 對應：AC-4、AC-10
- [x] T6：測試：Section 4 單獨打包的端到端；四段樣本（Section 2、3 含單選、配對）
  - 影響：`tests/test_exam.py`
  - 對應：AC-6、AC-7、AC-11
- [x] T7：實際合成 `s1-tour-0002` ＋ 修好的 `s4-roman-0002`（兩段、20 題）
  - 驗證：`results/out/exams/s1-tour-0002/` 兩個檔案在，過 schema
  - 對應：AC-5（Section 1、4 的部分）、AC-9
- [x] T8：一個指令看結果（`exam … --open`）
  - 影響：`src/exam.py`、`src/core/preview.py`
  - 對應：AC-5、AC-12
- [x] T9：README（合成、看結果、3.0 是草案不得上傳、被 AI 審稿擋下怎麼辦）
  - 備註：「3.0 是草案不得上傳」在 #282 合併後改成「可以上傳」
  - 對應：AC-13
- [x] T10：用網站自己的檢查程式再驗一次單獨題組的 2.2；確認網站拒收 3.0
  - 備註：2.2 用網站的檢查程式驗過；「拒收 3.0」在 #282 合併後不再適用
  - 對應：AC-8
- [x] **#283**：單選、配對的出題流程（抽籤、plan、寫稿、驗證、盲答、AI 審稿）；Section 2、3 的主題與實際出題；重跑合成成 40 題
  - 對應：AC-1、AC-2、AC-3、AC-4 與 AC-5 的「40 題、四段」

### 產出前對照
- 未被任務負責的 AC：無（AC-1、AC-2、AC-3 整條，AC-4、AC-5 的四段 40 題，在 #283）
- 對不到 AC 的任務：無

## 待釐清
- [ ] 無（主管已決定格式、考卷 id、拆成兩張）。題組資料夾裡 Section 2、3 的 `paper.json` 細節由 #283 定，合成只要求它有 `blocks`
