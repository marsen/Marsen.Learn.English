# Question.Generator

雅思聽力 Section 1 填空題的產題工具。輸出一套題的 **兩個檔案**：

- `set.json` — 題目卷、標準答案、時間軸（不含逐字稿）、來源紀錄
- `audio.mp3` — 錄音

流程：`draw` → `generate plan` → `paper` → `generate script` → `validate` → `generate blind` → `blind` → `review` → `speak` → `bundle`

完整流程與各步驟規格見 [`docs/pipeline.md`](docs/pipeline.md)。

## 快速開始

```bash
node src/cli.mjs draw --seed 42 --out sets/s1-demo-0001
node src/cli.mjs generate plan sets/s1-demo-0001      # 寫出 prompt，交給 AI，回覆存到 responses/plan.json 後再跑一次
node src/cli.mjs paper sets/s1-demo-0001
node src/cli.mjs generate script sets/s1-demo-0001
node src/cli.mjs validate sets/s1-demo-0001
node src/cli.mjs generate blind sets/s1-demo-0001 && node src/cli.mjs blind sets/s1-demo-0001
node src/cli.mjs review sets/s1-demo-0001 --by 你的名字   # 人工審稿
node src/cli.mjs speak sets/s1-demo-0001                 # 需要 Python 與 Kokoro，見 speech/kokoro/
node src/cli.mjs bundle sets/s1-demo-0001 --out out
node src/cli.mjs status sets/s1-demo-0001                # 看指紋鏈哪裡過期
```

`npm test` 跑全部測試（不需要 Python、網路或錄音檔）。

## 可抽換的部分

| 要換的 | 位置 | 介面 |
|---|---|---|
| 文字生成（出題、逐字稿、盲答） | `src/providers/text/` | `generate({kind, prompt, dir}) → {status:"done", data, model?} \| {status:"pending", instructions}` |
| 語音合成 | `src/providers/speech/` | `synthesize({setDir, outDir, ...}) → {audioPath, timingPath}` |

新增提供者：加一個檔案，登記在該資料夾的 `index.mjs`，用 `--text <名>` / `--speech <名>` 選用。預設文字是 `manual`（人工把 prompt 交給 AI），語音是 `kokoro`。`timing.json` 的格式是語音提供者的共同契約，見 `docs/spec.md`。

## 打包格式（`bundle` 輸出）

```
out/<set_id>/set.json    schema_version, set_id, title, topic, question_count,
                         paper, answers, timing, audio{file,bytes,sha256,seconds}, provenance
out/<set_id>/audio.mp3
```

下游（網站的發佈工具）用 `readBundle()`（`src/steps/bundle.mjs`）讀取並檢查完整性。沒審稿的題組預設不能打包，要明確加 `--allow-unreviewed`。

## 目錄

- `src/cli.mjs` 入口，只做指令分派
- `src/steps/` 流程步驟，每步一個檔案（AI 步驟是資料夾：`prompt.md` ＋ `index.mjs`），順序見 `steps/index.mjs`
- `src/commands/` 維護與 AI 操作指令；`src/core/` 多步共用的零件；`src/providers/` 可抽換的文字與語音提供者
- `data/` 主題庫與題型配方　`config/` 考試設定
- `speech/kokoro/` Kokoro（Python）語音合成
- `sets/` 產出的題組（不進版控；內容放私有 repo）
- `docs/` 規格與流程

## 環境

Node ≥ 20。語音合成另需 Python 與 Kokoro 模型；Python 路徑用環境變數 `QG_PYTHON` 指定。

## Python 版：run 與 notebook

環境用 [uv](https://docs.astral.sh/uv/) 管理（`brew install uv`）。第一次 `uv sync` 會在專案內建 `.venv/` 並照 `uv.lock` 裝好；
想清掉就刪 `.venv/`，要重建再 `uv sync`。只要核心（不錄音、不開 notebook）：`uv sync --no-dev --no-group speech`。

```
uv run python -m qgen run sets/<id> --seed 42            # 照順序跑，沒做的才做；遇到要 AI 回覆或審稿就停（結束碼 3）
uv run python -m qgen run sets/<id> --from script --until validate
uv run python -m qgen run sets/<id> --dry-run            # 只看每一步會怎麼處理
uv run python -m qgen run sets/<id> --from script --until script --force   # 重做一步（舊回覆改名 .bak.json 保留）
uv run python -m qgen run sets/<id> --seed 42 --text claude --out out   # 自動：plan、script、盲答都呼叫 claude -p，一路跑到審稿
uv run pytest                                            # 測試
```

Notebook：`notebooks/pipeline.py` 是正本（jupytext percent 格式），`uv run jupytext --to ipynb notebooks/pipeline.py` 產生 .ipynb，
`uv run jupyter lab` 從專案根目錄開。每一格只呼叫 `run_step(...)`，狀態都在檔案與指紋鏈裡，可以全跑、單格跑、亂序跑。

AI 回覆有兩種方式：預設**手動**（停下來，把 `prompts/*.md` 給任何 AI，回覆存成 `responses/*.json`；notebook 裡有貼上畫面），
或 `--text claude` **自動**（用 Claude Code 的 `claude -p`，不需要 API key，走你的訂閱；每次都是全新的對話、在空資料夾執行，
所以盲答看不到答案）。沒有 `claude` 指令就只能手動。要接別的 AI，在 `qgen/providers/text/` 新增一個提供者並登記即可。
