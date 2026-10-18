# Question.Generator

雅思聽力 Section 1（表格填空）的出題工具。輸出一套題的**兩個檔案**：

- `set.json` — 題目卷、標準答案、時間軸（不含逐字稿）、來源紀錄
- `audio.mp3` — 錄音

流程：抽籤 → plan（AI）→ 題目卷 → script（AI）→ 驗證 → 盲答（AI）→ 比對 → AI 審稿 → 錄音 → 打包。

**這個 repo 只負責生成。人工審稿延後到下游**：打包不要求審稿，成品的 `provenance.review` 是 `null`（待審），程式的所有示警（`provenance.warnings`）與 AI 審稿結果（`provenance.ai_review`）隨成品帶走，讓下游審稿的人看得到疑點。

## 快速開始

需要 [uv](https://docs.astral.sh/uv/)（`brew install uv`）。錄音另需系統有 `ffmpeg`，以及 Kokoro 模型（見〈錄音〉）。

```bash
uv sync                                       # 第一次：建立 .venv 並照 uv.lock 安裝
uv run jupyter lab notebooks/pipeline.ipynb   # 用 notebook 出題（建議）
uv run python -m src doctor                  # 檢查這台機器能做什麼（ffmpeg、Kokoro、claude 指令…）
uv run pytest                                 # 測試
uv run ruff check .                           # 靜態檢查
```

### 開啟 notebook

兩種方式，擇一：

- **瀏覽器（JupyterLab）**：在終端機執行 `uv run jupyter lab notebooks/pipeline.ipynb`。
- **VS Code**：安裝 Jupyter 外掛，開啟 `notebooks/pipeline.ipynb`，右上角選 Kernel → Python 環境 → 專案裡的 `.venv`（`uv sync` 之後就會出現），再按 Run All。

第一次用要先 `uv sync`。程式改過之後，要重啟 kernel（Restart Kernel）才會用到新的。

### 用 notebook 出題

`notebooks/pipeline.py` 是正本（jupytext 格式），`pipeline.ipynb` 由它產生：`uv run jupytext --to ipynb notebooks/pipeline.py`。

1. 最上面的控制區按「🎲 抽新題」（可先選主題），題組自動命名為 `s1-<主題簡稱>-0001`（例如 `s1-airport-0001`） 並設為目前題組；也可以從下拉選單選舊的題組。選擇存在 `results/sets/.ui.json`，重開也記得。
2. 控制區選 AI 回覆方式：**自動**（呼叫 `claude -p`）或**手動**（停下來，在格子裡貼回覆）。
3. 按工具列的 ▶▶ 全部執行，或一格一格跑。每格對應流程的一步，標頭顯示輸入檔、輸出檔、執行前狀態與執行秒數。
4. 審稿那一格（選用）顯示審稿報告、題目卷與逐字稿，輸入姓名按「通過並繼續」才會登記人工審核。**程式不會替你蓋審稿章。**不審也能打包。
5. 最後一格「試做／檢查」：題目卷（雅思答題卷樣式）、錄音播放器、答案、盲答核對、逐字稿放在同一個畫面。

某一步要重做，在那一格加 `force=True`（舊的 AI 回覆會改名成 `*.bak.json` 保留）。

## 命令列

```bash
uv run python -m src run results/sets/<id> --seed 42 --text claude   # 抽籤並一路跑到審稿；--text claude 自動呼叫 claude -p
uv run python -m src run results/sets/<id> --from script --until validate      # 只跑一段
uv run python -m src run results/sets/<id> --dry-run                           # 只列出每一步會怎麼處理
uv run python -m src run results/sets/<id> --by 你的名字                    # 在這裡人工審稿（選用）；不加 --by 就不審，成品標待審
```

`run` 只靠檔案與指紋鏈判斷：已是最新的步驟略過；要 AI 回覆（手動）或審稿時停下來，結束碼 3，補完再跑同一行會接著往下；上游改過、被手動改過或驗證沒過時停下來說明，不會自己重做（`--force` 才重做）。結束碼：0 完成、1 失敗或卡住、2 用法錯誤、3 等人。

單步指令（`python -m src` 不加參數會顯示完整用法）：

| 指令 | 做什麼 |
| --- | --- |
| `draw --seed N [--topic …] [--variant …] --out results/sets/<id>` | 抽籤，產生骨架與題目卷；同一個 seed 抽出同樣的題 |
| `generate plan／script／blind <資料夾> [--text manual／claude]` | 透過文字提供者跑一步 |
| `prompt`、`assemble` | 手動版：印出給 AI 的 prompt；把 AI 的回覆組回題組檔案 |
| `paper`、`preview`、`validate`、`blind` | 題目卷、預覽頁、驗證、盲答與標準答案比對 |
| `report <資料夾>` | 產出審稿報告 `review-report.md`（程式示警＋AI 審稿結果） |
| `review <資料夾> --by 姓名` | 人工審稿放行 |
| `review <資料夾> --accept-ai-review` | AI 審稿經程式判定「通過」才能用；成品標 `kind: ai` |
| `speak`、`bundle <資料夾> [--out <資料夾>]` | 錄音與時間軸；輸出 `set.json` ＋ `audio.mp3` |
| `status`、`accept`、`stamp` | 看指紋鏈、手改後重新認可、替舊題組補登記 |
| `snapshot <資料夾>` | 替舊題組補內容快照（見下方〈指紋鏈與過期〉） |
| `stats [sets 資料夾]` | 統計：逐字稿重寫次數、盲答警示率、各步驟次數與平均耗時、驗證最常觸發的規則 |
| `doctor` | 檢查環境：Python、題庫、ffmpeg、Kokoro 模型與套件、`claude` 指令、notebook 套件 |

## AI 回覆：自動或手動

- **手動**（預設）：停下來，把 `results/sets/<id>/prompts/<步驟>.md` 交給任何 AI，回覆的 JSON 存成 `responses/<步驟>.json`，再跑一次。盲答要用**全新的對話**，且不能附上答案。
- **自動**（`--text claude`）：呼叫 Claude Code 的 `claude -p`，不需要 API key，走你的訂閱。每次都是全新的對話、在空的暫存資料夾執行（看不到專案檔案），所以盲答看不到答案。驗證沒過時，把問題清單附在 prompt 後面自動重寫逐字稿，最多 2 次，還不過就停下來。沒有 `claude` 指令就只能手動。

指紋鏈會誠實記錄每一步的 `mode`（manual／claude）與 `model`。

## 審稿報告與 AI 審稿（選用）

`run` 跑到審稿這一步時（就算人工審稿被略過）一定會產出 `results/sets/<id>/review-report.md`，把**程式所有示警**（驗證的 warn 級規則、盲答比對 B1–B3，每條有編號 w01、w02…）列在一起，不會再只躺在輸出裡沒人看。也可以單獨跑 `python -m src report <資料夾>`。

`ai_review` 這一步：用 `--text claude`（自動模式）時**預設會做**（`--no-ai-review` 關掉）；手動模式不做，要做加 `--ai-review`。它用全新的 AI 對話扮演沒看過這題的審稿人，**逐條裁決每個示警是誤報（ok）還是真問題（problem）**，並找其他問題（歧義、證據句、陷阱、自然度、前後矛盾）。結果寫進 `ai_review.json`，也進報告。

放不放行**由程式判定，不採信 AI 自己說的**，要全部符合才算「通過」：驗證是最新且通過、AI 審稿是最新的（上游改過就過期）、每條示警都被裁決為 ok 且附理由、沒有 warn／block 級的 AI 發現。通過時 `--accept-ai-review` 才會蓋章，章是 `kind: ai`（`by: ai:<模型>`），**不會冒充人工審核**；沒通過就停下來等人看報告。人工審稿（`--by`）永遠可用，蓋的是 `kind: human`。

```bash
uv run python -m src run results/sets/<id> --text claude --ai-review --accept-ai-review   # 通過就由 AI 放行（kind: ai），否則停在審稿等人
```

## 資料夾

```
src/                程式（Python 套件，指令是 python -m src）
  cli.py            入口：指令名稱 → 步驟或指令
  paths.py          所有路徑只在這裡定義（content/、results/，可用 QG_RESULTS 換位置）
  orchestrator.py   run：照順序跑一段、略過最新的、遇到要人做的就停
  steps/            流程步驟，順序在 steps/__init__.py；AI 步驟是資料夾（prompt.md ＋ __init__.py）
  commands.py       prompt、assemble、generate、preview、status、accept、stamp、snapshot、report、stats、doctor
  core/             共用零件：指紋鏈（meta）、事件記錄（events）、答案比對、題目卷、預覽、亂數
  doctor.py         環境檢查
  providers/text/   文字提供者：manual、claude（claude -p）
  providers/speech/ 語音提供者：kokoro
  nb.py nb_ui.py nb_state.py   notebook 的介面
content/            原料與規則（你維護，進版控）
  topics/           主題庫（每個主題一個 JSON）
  recipes/          陷阱配方（拼字、相近數字、自我更正、干擾項、換句話說）
  exam-profile.json 考試設定（題數、字數、停頓秒數等）
results/            產物（整個不進版控）
  sets/             製作中的題組
  out/              打包輸出
schema/             set.json 的 JSON Schema（和網站那端的契約）
speech/kokoro/      Kokoro 語音合成（Python 腳本與模型）
notebooks/          pipeline.py／.ipynb
tests/              測試（fixtures 測試資料、golden 回歸基準）
```

每套題一個資料夾 `results/sets/<id>/`：`skeleton.json`、`plan.json`、`paper.json`、`script.json`、`check.json`、`content.json`（抽題當時的主題、配方、設定快照）、`meta.json`、`events.jsonl`（每次執行的記錄）、`preview.html`、`prompts/`、`responses/`、`audio/`。

### 指紋鏈與過期

`meta.json` 記錄每個階段產物的指紋（雜湊）與它依據的上游指紋。上游改了，下游自動標為過期；用 `status` 看，手動改檔後用 `accept --note "改了什麼"` 重新認可並留下記錄。錄音也在鏈裡：記的是 `full.mp3` 與 `timing.json` 的內容指紋（不看修改時間），逐字稿或題目卷改了、錄音檔被換掉，都會標過期。

抽題時主題、配方、考試設定會複製進題組的 `content.json`，之後改題庫**不會**影響進行中的題組，只影響之後抽的題。沒有快照的舊題組仍跟著題庫走（改了會標過期）；用 `snapshot <資料夾>` 補快照，前提是題庫還和抽題當時一樣。

## 打包格式

```
results/out/<set_id>/set.json    schema_version, set_id, title, topic, question_count,
                         paper, answers, timing, audio{file,bytes,sha256,seconds}, provenance
results/out/<set_id>/audio.mp3
```

格式的正式規格是 `schema/set.schema.json`（JSON Schema，`tests/test_schema.py` 用真實打包結果驗證）；改格式要同時升 `schema_version`。

成品的 `provenance.review` 有 `kind`：`human`（人工）或 `ai`（AI 放行，程式判定通過）；AI 審稿的模型與時間在 `provenance.ai_review`。

沒審稿的題組照樣打包（`review` 是 `null`＝待審）；示警與 AI 審稿結果在 `provenance.warnings`、`provenance.ai_review`，AI 的裁決（`ai_ruling`）附在每條示警上。下游讀取用 `src/steps/bundle.py` 的 `read_bundle()`，會檢查兩個檔案都在、錄音的雜湊與大小對得上。

## 錄音（Kokoro）

- `speech/kokoro/models/` 放 `kokoro-v1.0.onnx` 與 `voices-v1.0.bin`（不進版控）。
- 需要 `ffmpeg`；`faster-whisper` 只有加 `--asr` 時才需要。
- 呼叫 Kokoro 的 Python 預設是目前這個環境的 Python，可用環境變數 `QG_PYTHON` 指定。

## 新增或替換

- **新主題**：複製 `content/topics/` 裡一個既有檔案改寫（說話者、表單、情境、欄位池），之後抽籤會自動納入。
- **新的文字提供者**：在 `src/providers/text/` 新增一個檔案，介面是 `generate(kind, prompt, dir)` → `{"status": "done", "data": …}` 或 `{"status": "pending", "instructions": …}`，登記在該資料夾的 `__init__.py`，用 `--text <名>` 選用。
- **新的語音提供者**：`src/providers/speech/`，輸出 `audio/full.mp3` 與 `audio/timing.json`。時間必須取自實際合成的音檔，不能用文字長度估算。

## 環境變數

| 變數 | 用途 |
| --- | --- |
| `QG_PYTHON` | 指定呼叫 Kokoro 用的 Python |
| `QG_RESULTS` | 把 `results/`（題組與輸出）放到別的位置，例如雲端硬碟或私有 repo |
| `QG_CLAUDE_BIN` | 指定 `claude` 指令的位置（測試或自訂安裝） |
