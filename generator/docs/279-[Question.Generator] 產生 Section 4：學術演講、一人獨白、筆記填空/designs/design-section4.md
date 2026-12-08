# Design: 產生 Section 4（學術演講、一人獨白、筆記填空）

**來源**：issue #279 的驗收條件（判級 `build`：寫 design、不寫 spec）。AC-1 到 AC-7 是 issue 的七條，AC-8、AC-9 是商業主管補的（set.json 標明 section；附一行指令的說明）。

## 內容

### section 在 set.json 怎麼表示

- 最上層加整數欄位 `ielts_section`（1–4）。版本升到 **2.2**（`schema_minor` 2，大版號不變，屬於相容的改動）。讀的一方遇到沒有這個欄位的舊檔，當成 1。
- 不叫 `section`：題目卷的每一列已經用 `section` 當分段標題。
- Section 1 重新打包也會寫 `ielts_section: 1`。#281 的 Section 2、3 沿用同一個欄位，不用再改格式。
- `paper.type` 維持 `form_table`，題號維持 q01–q10。`schema/set.schema.json` 同步更新。

### section 在工具裡怎麼流動

| 位置 | 表示法 |
| --- | --- |
| 主題檔 `content/topics/*.json` | `"section": 4`（原本就有的欄位，沒寫當 1）。抽籤的唯一依據 |
| 配方、考試設定 | `content/recipes/section4.json`、`content/exam-profile-section4.json`；Section 1 的兩個檔不動。`load_content()` 把 Section 4 的主題、配方、設定放進 `content["sections"]["4"]`，檔案不存在就略過；最上層的 `topics`、`recipes`、`profile` 維持只有 Section 1，原本讀這三項的程式（notebook 的主題選單、doctor、既有測試）不用改 |
| 題組的 `skeleton.json` | 不是 1 時才多一個 `ielts_section`（Section 1 的骨架一個字都不變）。之後每一步都從這裡知道是哪個 section |
| 題組的 `content.json` 快照 | 抽籤當下那個 section 的主題、配方、設定，下游步驟照舊只讀快照 |
| `set.json` | `ielts_section` |

### Section 4 和 Section 1 的流程差在哪

步驟和順序完全一樣（抽籤 → plan → 題目卷 → script → 驗證 → 盲答 → 比對 → AI 審稿 → 錄音 → 打包），差別只有：

| 步驟 | Section 1 | Section 4 |
| --- | --- | --- |
| 抽籤 | 只在 section 1 的主題裡抽 | `--section 4`，或由 `--topic` 的主題推出；只在那個 section 的主題裡抽，用那個 section 的配方和設定 |
| 選角 | A、B 兩人（原本的程式路徑不動） | 主題只有一位說話者：只選 A，中年或老年，不是播報員，不拼字 |
| plan、script、AI 審稿的指示 | `prompt.md`（一個位元組都不動） | `prompt.s4.md`；`read_prompt`、`prompt_hash` 多一個 section 參數，預設 1；沒有專用檔的步驟（盲答、補答案）沿用 `prompt.md` |
| 驗證 | 規則不改 | 同一套規則；設定檔 `min_warmup_turns: 1`、字數 600–750；`instruction_limit` 多認「ONE WORD ONLY」 |
| 錄音 | 參數完全不變 | 多帶 `--section`、`--first-question`；播報：「Section 4. You will hear a lecture about …」→ 看題 30 秒（設定檔 `preview_seconds`）→「Now listen carefully and answer questions 1 to 10.」→ 整場演講不中斷 →「That is the end of Section 4 …」→ 30 秒檢查。題號範圍由設定檔的 `first_question` 和題數決定 |
| 打包 | `ielts_section: 1` | `ielts_section: 4` |
| 命名 | `s1-<主題簡稱>-NNNN` | `s4-<主題簡稱>-NNNN` |

一行指令：`run --new --section 4 --text claude` 自動抽籤、取名、跑到打包。看結果：`preview <題組> --open`（有錄音時預覽頁多一個播放器）。

### 檔案清單

- 新增：`content/topics/` 3 個學術主題、`content/recipes/section4.json`、`content/exam-profile-section4.json`、`src/steps/{plan,script,ai_review}/prompt.s4.md`、`tests/test_section1_unchanged.py`、`tests/test_section4.py`、`tests/fixtures/section1-draw-baseline.json`
- 修改：`src/content.py`、`src/steps/draw.py`、`src/core/cast.py`、`src/core/prompt_kit.py`、`src/core/meta.py`、`src/core/answer.py`、`src/core/preview.py`、`src/steps/{plan,script,ai_review}/__init__.py`、`src/steps/speak.py`、`src/steps/bundle.py`、`src/providers/speech/mixed.py`、`src/commands.py`、`src/orchestrator.py`、`src/cli.py`、`src/nb_state.py`、`speech/common/timeline.py`、`speech/mixed/make_audio.py`、`schema/set.schema.json`、`tests/test_schema.py`（版本號）、`README.md`
- 不動：Section 1 的主題、配方、設定、三份 `prompt.md`、`tests/golden/`

### 這次不做

notebook 選 section 的介面（notebook 的新題只抽 Section 1）；`revoice`、`cast --recast` 支援一人；舊的 Kokoro 提供者支援 Section 4；盲答的專用指示；題號位移；Section 2、3。

## 任務

- [ ] T1：鎖住 Section 1 現在的抽籤結果（種子 1–50，改任何東西之前先記下）
  - 影響：`tests/test_section1_unchanged.py`、`tests/fixtures/section1-draw-baseline.json`
  - 驗證：`uv run pytest tests/test_section1_unchanged.py`
  - 對應：AC-6
- [ ] T2：內容與抽籤：3 個學術主題、Section 4 的配方與設定、`load_content` 與 `draw` 依 section 抽
  - 影響：`content/`、`src/content.py`、`src/steps/draw.py`、`src/nb_state.py`
  - 驗證：`tests/test_section4.py`（三個主題都抽得出 10 題；Section 1 抽不到學術主題）
  - 對應：AC-3、AC-6
- [ ] T3：一人選角
  - 影響：`src/core/cast.py`、`src/steps/draw.py`
  - 驗證：`tests/test_section4.py`；原本的 `tests/test_cast.py` 不改就通過
  - 對應：AC-2、AC-6
- [ ] T4：Section 4 的指示檔與 section 參數；`instruction_limit` 多認新寫法
  - 影響：三份 `prompt.s4.md`、`src/core/prompt_kit.py`、`src/core/meta.py`、`src/core/answer.py`、三個 AI 步驟
  - 驗證：`tests/test_section4.py`（Section 4 用專用檔；`prompt.md` 的雜湊和 main 相同）；實際跑一套到 AI 審稿
  - 對應：AC-2、AC-4、AC-6
- [ ] T5：錄音：一人、Section 4 的播報與看題時間
  - 影響：`speech/common/timeline.py`、`speech/mixed/make_audio.py`、`src/providers/speech/mixed.py`、`src/steps/speak.py`
  - 驗證：`tests/test_section4.py`（假模型排出的事件順序）；`tests/test_mixed_audio.py` 不改就通過；實際錄一套
  - 對應：AC-2、AC-6
- [ ] T6：打包：`ielts_section`、版本 2.2、schema
  - 影響：`src/steps/bundle.py`、`schema/set.schema.json`、`tests/test_schema.py`
  - 驗證：`uv run pytest tests/test_schema.py`；用網站自己的檢查程式驗 Section 1 和 Section 4 的 `set.json`
  - 對應：AC-7、AC-8
- [ ] T7：一行指令抽題到打包（`run --new`）、預覽頁加播放器與 `preview --open`、命名 `s4-…`
  - 影響：`src/orchestrator.py`、`src/commands.py`、`src/core/preview.py`、`src/cli.py`、`src/nb_state.py`
  - 驗證：`tests/test_section4.py`（有錄音有播放器、沒錄音沒有；golden 預覽不變）；實際用一行指令產生一套
  - 對應：AC-1、AC-5
- [ ] T8：實際產生一套 Section 4（主題由抽籤決定），README 補說明
  - 影響：`README.md`；產物在 `results/`（不進版控）
  - 驗證：`set.json`、`audio.mp3` 存在；`preview --open` 看得到題目卷、答案、聽得到錄音
  - 對應：AC-1、AC-2、AC-4、AC-5、AC-9

### 產出前對照
- 未被任務負責的 AC：無
- 對不到 AC 的任務：無

## 待釐清
- [ ] 無（主管已決定格式、抽籤、選角、指示檔、錄音播報的做法）
