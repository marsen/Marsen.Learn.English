# Question.Generator 規格：產題流程

範圍：產生雅思 Section 1 表格填空聽力題所需的全部資料，輸出**一個錄音檔（`audio.mp3`）和一個結構檔（`set.json`）**。不含測驗頁、帳號、評分介面；那些由下游（網站）使用本工具的輸出。

規則：已定案的寫明；還沒決定的寫 `<<TBD>>`，不先假設答案；尚未實作的標「設計中」。

欄位與檔案格式的細節沿用 `docs/spec.md` 的附錄 B 到 O（那份是舊系統的完整規格，含已移走的網站部分；本文件與它衝突時以本文件為準）。

---

## 1. 這個工具做什麼

```
一句主題短語 ──► 一套題：題目卷、標準答案、時間軸、錄音
```

- 程式負責所有結構與檢查（抽籤、組題目卷、驗證、比對、打包）。
- AI 負責需要語言能力的部分（主題、答案內容、對話逐字稿、盲答）。
- 人負責放行（審稿）。
- 語音合成交給語音提供者。
- AI 與語音都做成**可抽換的提供者**，換一個不需要改流程。

---

## 2. 流程總表

| # | 步驟 | 誰做 | 輸入 → 輸出 | 狀態 |
| --- | --- | --- | --- | --- |
| 0 | **topic**（產生＋驗證） | AI 產生、程式驗證 | 一句短語 → 通過驗證的主題檔，寫入主題庫 `data/topics/` | 手動呼叫 AI；驗證目前只有測試，沒有指令 |
| 1 | **draw** | 程式 | 主題庫的主題＋配方＋考試設定＋種子 → `skeleton.json`、`paper.json` | 已實作 |
| 2 | **plan** | AI | `skeleton.json` → `plan.json` | 已實作 |
| 3 | **paper** | 程式 | `skeleton`＋`plan` → `paper.json` | 已實作 |
| 4 | **script** | AI | `plan.json` → `script.json` | 已實作 |
| 5 | **validate** | 程式 | 全部 → V1–V15 結果 | 已實作 |
| 6 | **blind** | AI（全新對話） | `paper`＋`script` → `check.json` | 已實作 |
| 7 | **blind 比對** | 程式 | `plan` vs `check` → 警示 | 已實作 |
| 8 | **review** | 人 | 逐字稿＋警示 → 審稿記錄 | 已實作 |
| 9 | **speak** | 語音提供者 | `script` → `audio/full.mp3`、`audio/timing.json` | 已實作（Kokoro；真實合成須在有模型的環境跑） |
| 10 | **bundle** | 程式 | 全部 → `set.json`＋`audio.mp3` | 已實作 |

貫穿全程的是 `meta.json`（指紋鏈，見 §5）。

**步驟間的依賴：** 主題庫的主題 → skeleton → plan → script → validate → blind／review → speak → bundle。上游變了，下游標「過期」。

---

## 3. 資料夾與檔案

```
data/topics/<主題>.json        主題庫：通過驗證的主題檔，所有題組共用（見 §4.0）
data/recipes/section1.json     陷阱配方（規則，屬於程式）
config/exam-profile.json       考試設定（規則，屬於程式）
src/                           程式（見下方「程式結構」）
speech/<提供者>/               各語音提供者的實作（Kokoro 為 Python）
results/sets/<set-id>/         製作中的題組，每套題一個資料夾（不進版控）
  skeleton.json  plan.json  paper.json  script.json  check.json
  meta.json   preview.html
  prompts/<kind>.md  responses/<kind>.json     （人工模式用）
  audio/full.mp3  audio/timing.json
results/out/<set-id>/set.json  audio.mp3       打包輸出（不進版控）
```

- `results/` 是產物，不進版控；其中 `sets/` 是**製作中的中繼物**，`out/` 是**最終產出**。
- 目前程式使用的仍是根目錄的 `sets/`、`out/`（含 `retired/`）；改名為 `results/` 是目標，尚未實作。`retired/`（淘汰的題組）怎麼處理 <<TBD>>。
- 題組內容由使用者另外管理（例如私有 repo 掛成 submodule）。

### 程式結構

```
src/
  cli.mjs            入口：只做「指令名稱 → 步驟或指令」的分派
  runner.mjs         步驟的共通流程：寫檔、登記指紋鏈、輸出訊息
  content.mjs        載入主題庫、配方、考試設定
  pipeline.mjs       AI 步驟的共用流程（組 prompt、套用回覆、文字提供者）
  steps/             每個流程步驟一個檔案（程式步驟）或一個資料夾（AI 步驟：prompt.md＋index.mjs）
    index.mjs        步驟清單，流程順序只在這裡定義
    draw.mjs  plan/  paper.mjs  script/  validate.mjs  blind/
    blind-compare.mjs  review.mjs  speak.mjs  bundle.mjs
  commands/          維護與 AI 操作指令（prompt、assemble、generate、preview、status、accept、stamp）
  core/              多步共用的零件：指紋鏈（meta）、比對（answer、normalize、grade）、prompt 零件、錯誤型別
  providers/         可抽換的文字與語音提供者
```

每個步驟檔案頂端的中文註解寫明「讀什麼、寫什麼、做什麼」，並宣告 `name`、`kind`（program／ai／human／provider）、`needs`、`produces`。指令 `blind` 是盲答**比對**（`blind-compare`）；叫 AI 做盲答用 `generate blind` 或 `prompt blind`。

### 題組的生命週期

1. **製作中**：題組在 `results/sets/<id>/`，走完步驟 1–10。
2. **驗收**：你審稿（步驟 8），並把 `out/` 的檔案部署到網站或資料庫後，在實際環境確認。
3. **清除**：確認通過後，才清掉 `results/sets/<id>/`。部署後若發現問題，要改就需要資料夾裡的 `plan`、`script`、`meta`，所以清除在「網站上驗收完」之後，不是部署之後。
4. 清除目前沒有指令 <<TBD>>。

主題庫的修改只影響之後抽的題；製作中的題組若主題檔被改過，指紋鏈會標「過期」，由你決定要不要重抽。已部署並清除的題組不再依賴主題庫。

---

## 4. 各步驟

### 4.0 topic（產生＋驗證）

**目的：** 由一句短語產生主題檔，驗證通過後才寫入主題庫 `data/topics/`。主題檔描述「這套題講什麼」：情境、說話者、表單長相、可抽的欄位、變體。

**輸入：** 短語（例如「機場出辦」「辦理住宿」）。
**輸出：** `data/topics/<主題>.json`，**只有通過驗證才寫入**。
**目前狀態：** 手動呼叫 AI 產生；驗證只有 `tests/draw.test.mjs` 對現有三個主題檔跑的測試，沒有可對任意主題檔執行的指令。

**循環：** AI 產生 → 程式驗證 → 不通過就帶原因重寫（上限比照 plan、script：2 次）→ 通過才寫入主題庫。

**主題庫是共用的。** 所有題組從同一份主題檔抽題。主題生成後預期的修改多半是擴充（例如加上班族或學生的角色），不會大改。修改記錄的方式 <<TBD>>。

**格式：** 沿用 `spec.md` 附錄 D（`id`、`title`、`section`、`speakers[]`、`form{title,instruction,rows[],section_styles?}`、`variants[]`、`fields_pool[]`）。

**驗證規則（設計草案，待你確認）：**

| 規則 | 檢查 | 等級 |
|---|---|---|
| T1 | 必要節點齊全，型別正確（附錄 D） | 擋 |
| T2 | `speakers` 至少 2 位，id 不重複 | 擋 |
| T3 | `variants` 至少 2 個，id 不重複 | 擋 |
| T4 | `fields_pool` 的 `field_id` 不重複；`type`、`answer_policy`、`allowed_traps` 的值都在已知列舉內（附錄 B） | 擋 |
| T5 | `form.rows` 的欄位集合等於 `fields_pool` 的集合；`also` 指到的欄位同 `group` | 擋 |
| T6 | `template` 恰好含一個 `{}`；`{其他欄位}` 必須存在 | 擋 |
| T7 | 同一 `section` 的列連續 | 擋 |
| T8 | 每個變體可用欄位至少 18 個 | 擋 |
| T9 | 試抽：對每個變體、每種配方各 dry-run 一次 `draw`，必須排得出來 | 擋 |
| T10 | 固定列（`printed`）內容與 `says` 不含真實人名、真實電話（沿用 V12 的虛構規則） | 擋 |
| T11 | 欄位數與型別分布合理（例如 `name_spelled` 與 `place` 的欄位不能多到無法滿足 `max_name_questions`） | 警示 |

其中 T2、T3、T5、T8，以及 T9 的一部分（用多個種子抽得出合法骨架），現有測試已經檢查；其餘是新增。

### 4.1 draw

**程式，不用 AI。** 由種子決定，同樣的輸入與種子產生同樣的骨架。

1. 抽一個變體（有些欄位只在特定變體出現）。
2. 抽一個陷阱配方（各種陷阱各幾題，加起來是 10）；不抽上一份用過的配方。
3. 從該變體的欄位池抽 10 個欄位；成組欄位一起抽或一起不抽；人名／街名／地名類答案不超過 3 題。
4. 依每個欄位允許的陷阱，把配方的陷阱配上去，每欄位一個陷阱。
5. 題號照表格由上到下排；沒抽到的欄位，整列從題目卷拿掉。

配不上就換一組欄位，最多 300 次；仍失敗就換配方；全失敗回報 `NO_ELIGIBLE_CANDIDATE`。

**輸出：** `skeleton.json`（附錄 G）、`paper.json`（空白題目卷）、`meta.json`、`preview.html`。

### 4.2 plan

**AI。** 讀骨架，替每個欄位編出具體答案（人名、地址、日期、電話全部虛構），並給出可接受的其他寫法 `accepted[]`；`self_correction` 與 `distractor` 另填 `wrong_value`。欄位、陷阱、比對規則、題號一律照骨架抄，AI 不得更動；程式在 `assemble` 時以骨架補回這些欄位。

**輸出：** `plan.json`（附錄 H）。

### 4.3 paper

**程式。** 依主題與骨架組出考生看的題目卷（表格、空格、分段、句型），不含答案。答案不得出現在標題、說明、該題所在那一列的標籤與印好的字。

### 4.4 script

**AI。** 以 `plan.json` 為唯一依據寫對話逐字稿，並為每個答案標出證據（`evidence`：第幾輪、原文引句）。

規則（驗證會檢查，見 §4.5）：

- 約 650–800 英文單字（±15%，只出警示）。
- 第 1 題前至少 3 輪不含答案；題與題之間至少隔 25 字。
- 口語自然，有停頓與重複。
- 逐字母拼字寫成 `H-A-R-G-R-E-A-V-E-S`。
- 答案必須唯一合理；易混淆數字、干擾值、聽錯的數字都要照陷阱規則寫進對話。

**輸出：** `script.json`（附錄 I）。

### 4.5 validate

**程式。** V1–V15（附錄 K），分「擋」與「警示」。有「擋」就不通過，要帶失敗原因讓 AI 重寫 plan 或 script，**最多重寫 2 次**，超過就停下來要人工處理（或明確加 `--force`）。每次重寫後整份重新驗證。

### 4.6 blind／blind 比對

**盲答：** 用一個全新的 AI 對話，只給題目卷與逐字稿，不給答案，讓它模擬考生作答。
**比對：** 規則 B1（與標準答案不符或沒答）、B2（列出備選且備選不是同義寫法）、B3（信心 low）。

盲答**只當警示**，不能取代人工審稿；有警示時狀態停在 `validated`。

### 4.7 review

**人。** 讀逐字稿與盲答警示後以 `review --by 姓名` 放行。放行要求：驗證與盲答都是最新且通過（盲答可有警示）。審稿後再改逐字稿，審稿標「過期」。

### 4.8 speak

**語音提供者。** 讀 `script.json` 與 `paper.json`，輸出 `audio/full.mp3` 與 `audio/timing.json`。

**錄音結構**（沿用 `spec.md` §5.3）：開場播報 → 看題留白 → 開始聽 → 第一組對話 → 播報與留白 → 下一組對話 → … → 結尾播報與 30 秒檢查時間。停頓點由題目分段與證據句自動推算，不寫死；留白預設 20 秒（`--pause`）。

**時間軸 `timing.json`** 是語音提供者之間的共同契約（附錄 O）：`set_id`、`total_seconds`、`events[]`，事件有 `announce`、`pause`、`turn` 三種。時間必須取自實際合成的音檔，不得用文字長度估算。

### 4.9 bundle

**程式。** 把審過、有錄音的題組變成兩個檔案。打包前檢查：

1. 必要檔案齊全（`meta`、`paper`、`plan`、`script`、`audio/full.mp3`、`audio/timing.json`）。
2. 驗證是最新且通過。
3. 已審稿；沒審稿預設不給打包，要明確加 `--allow-unreviewed`（警告會寫進輸出的來源紀錄）。
4. 時間軸每一輪的文字都等於逐字稿對應的那一輪（逐字稿改過就要重做錄音）。
5. 錄音檔不小於 10 KB。

**輸出：** `out/<set-id>/set.json`、`out/<set-id>/audio.mp3`。

---

## 5. 指紋鏈（`meta.json`）

每個階段記錄：本階段檔案的指紋（`hash`）、依據的上游指紋（`from`）、所用 prompt 的指紋、模型與模式（`model`、`mode`）、時間。

- 上游檔案被改，或 prompt 改了，該階段與其下游標「過期」。
- 階段狀態：`ok`、`stale`、`missing`、`failed`、`warned`。
- 題組狀態（由階段推導）：drawn → planned → scripted → papered → validated → blind_passed → reviewed → voiced → published。
- 人工改了某階段的檔案，用 `accept <階段> --note "改了什麼"` 重新認可，留下修改記錄；下游仍標過期，需重跑。
- `skeleton` 記錄抽題當時的主題檔、配方、考試設定的指紋；之後主題庫改了，製作中的題組會標「過期」。

---

## 6. 可抽換的提供者

**文字提供者**（`src/providers/text/`）

```
provider.name                                   字串，記進 meta 的 mode
provider.generate({ kind, prompt, dir })        kind：topic | plan | script | blind
  → { status: "done", data, model? }            data 為已解析的 JSON
  → { status: "pending", instructions, ... }    還需要人做事
```

- 目前只有 `manual`：把 prompt 寫成 `sets/<id>/prompts/<kind>.md`，等人把 AI 回覆存成 `responses/<kind>.json`，再執行一次同一個指令就會讀入。
- 接 API 的提供者：<<TBD>>。

**語音提供者**（`src/providers/speech/`）

```
provider.name
provider.synthesize({ setDir, outDir, pauseSeconds, checkSeconds, scenario, asr })
  → { audioPath, timingPath, log? }
```

- 目前只有 `kokoro`（呼叫 `speech/kokoro/make_audio.py`；Python 路徑由 `QG_PYTHON` 指定）。
- 輸出的 `timing.json` 格式是共同契約。
- 已知問題：逐字母拼字品質不穩（見 `docs/voice-cast-plan.md`）；澳洲、加拿大口音沒有；重音與音量沒有控制。

新增提供者：加一個檔案、登記在該資料夾的 `index.mjs`，用 `--text <名>`／`--speech <名>` 選用。

---

## 7. 輸出契約：`set.json` 與 `audio.mp3`

這是本工具對下游的唯一介面。

```
{
  "schema_version": 1,
  "set_id", "title", "topic", "question_count",
  "paper":   題目卷（不含答案）,
  "answers": 答案清單（含 answer_policy、accepted），
  "timing":  時間軸（只留 type/id/start/end/questions/seconds/group；不含逐字稿與說話者）,
  "audio":   { "file": "audio.mp3", "bytes", "sha256", "seconds" },
  "provenance": {
    "generator_version",
    "plan" / "script" / "blind": { model, mode, at, (blind: warnings) },
    "validate": { ok, block, warn, at },
    "review": { by, at } | null
  }
}
```

- 結構檔不含逐字稿。
- 讀取端應檢查 `schema_version`，並以 `audio.bytes`、`audio.sha256` 驗證錄音完整（`readBundle()` 已做這件事）。
- 設計中：改為獨立的 JSON Schema 檔，並在測試裡驗證輸出符合它。

---

## 8. 規則與設定

| 檔案 | 內容 |
| --- | --- |
| `config/exam-profile.json` | 考試規格（題數、看題與檢查秒數、只播一次）、逐字稿規則（字數、名字題上限、題間距、暖身輪數）、抽籤設定、虛構資料規則（電話前綴、email 網域、人名黑名單）；每項標來源（idp／third_party／product） |
| `data/recipes/section1.json` | 陷阱配方：每種配方各種陷阱各幾題，加起來等於題數 |

這兩個檔案是**出題規則**，不是題目內容，跟程式放在一起。目前只涵蓋 Section 1；之後要做其他 Section 時依 section 分檔。

**比對規則（`answer_policy`）**屬於本工具，因為它是題目資料的一部分：`exact_word`、`date_equivalence`、`digits_only`、`number_word`（附錄 F）。`src/core/answer.mjs`、`grade.mjs`、`normalize.mjs` 是唯一實作；下游要批改，使用它或使用 bundle 內的 `answers`。

---

## 9. 指令

| 指令 | 做什麼 | 狀態 |
| --- | --- | --- |
| `generate topic "<短語>"` | 產生並驗證主題檔，通過才寫入 `data/topics/`（文字提供者） | 設計中；目前手動呼叫 AI |
| `draw --seed N [--topic …] [--variant …] --out <資料夾>` | 抽籤 | 已實作（`--topic` 選 `data/topics` 的 id） |
| `generate plan／script／blind <資料夾> [--text manual]` | 透過文字提供者跑一步 | 已實作 |
| `prompt`、`assemble` | 手動版：印出 prompt；合併 AI 回覆 | 已實作 |
| `paper`、`preview`、`validate`、`blind` | 題目卷、預覽頁、驗證、盲答比對 | 已實作 |
| `status`、`accept`、`review`、`stamp` | 看指紋鏈、手改後認可、人工放行、補登舊題組 | 已實作 |
| `speak <資料夾> [--speech kokoro] [--pause 20] [--check 30]` | 產生錄音與時間軸 | 已實作 |
| `bundle <資料夾> --out <資料夾> [--allow-unreviewed]` | 輸出 `set.json`＋`audio.mp3` | 已實作 |

---

## 10. 待決事項

| # | 事項 | 狀態 |
| --- | --- | --- |
| 1 | 主題的產生與驗證合併成一步，通過才寫入 `data/topics/`；驗證做成可對任意主題檔執行的指令（規則 T1–T11 待你確認） | 目前手動呼叫 AI，之後再做 |
| 2 | 主題庫的修改記錄方式（例如加角色） | <<TBD>> |
| 3 | 題組清除的指令（驗收完成後清掉 `results/sets/<id>/`） | <<TBD>> |
| 4 | 資料夾重整：根目錄的 `sets/`、`out/` 改為 `results/`；入口、出口與文件的整理 | 討論中 |
| 5 | `set.json` 的 JSON Schema | 資料夾重整之後 |
| 6 | CLI 改為「指令 → handler」並統一退出碼 | 之後 |
| 7 | Python 固定環境（`requirements.txt`、模型路徑改成參數） | 之後 |
| 8 | 接 API 的文字提供者 | <<TBD>> |
| 9 | 部分答案算不算對 | 目前一律算錯 <<TBD>> |
| 10 | 時間軸是否做到句子層級 | 目前只做每一輪 <<TBD>> |
| 11 | 虛擬配音員與預錄字母庫、澳洲／加拿大口音 | `docs/voice-cast-plan.md`，等語音正式化時處理 |
| 12 | 開源前：license、CI、整理 `docs/spec.md`、轉 TypeScript、作者資訊 | 最後 |
