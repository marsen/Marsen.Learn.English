# Design：記錄並報告出題消耗的 token（#295）

**日期**：2026-11-26
**依據**：marsen/Marsen.Backlog#295（`build`：不寫 spec，要寫 design）

## 先確認的事實（2026-11-26 用 Claude Code 2.1.332 實際跑過）

`claude -p --output-format json` 的回覆是一個 JSON，裡面有：

| 欄位 | 意思 |
|---|---|
| `result` | AI 回的文字（原本 stdout 的內容，改從這裡拿） |
| `usage.input_tokens` | 沒吃到快取的輸入 token |
| `usage.cache_creation_input_tokens` | 寫進快取的輸入 token |
| `usage.cache_read_input_tokens` | 從快取讀的輸入 token |
| `usage.output_tokens` | 輸出 token |
| `total_cost_usd` | 估計費用（照牌價算；訂閱方案實際扣的是用量額度） |
| `modelUsage` | 用了哪個模型（例：`claude-opus-5-5`） |
| `duration_ms`、`num_turns`、`is_error` | 花多久、幾輪、有沒有出錯 |

## 做法

### 1. 呼叫 AI 時記下用量（AC-1）

- `providers/text/claude_cli.py`：指令加 `--output-format json`；從 `result` 取回覆文字，再照原本的 `extract_json` 取 JSON（取回覆的邏輯不變，AC-5）
- `generate` 回傳多帶一個 `usage`：`{input, cache_write, cache_read, output, cost_usd, model, api_seconds}`
- 同一行再記比較條件（2026-11-26 Marsen 同意補）：`prompt_hash`（這一步用的 prompt 雜湊，沿用現有的）、`claude_version`（`claude --version`，一次執行查一次）、`claude_args`（這次呼叫加的參數）
  - 理由：`claude -p` 會載入當下資料夾的 CLAUDE.md 和設定，子代理在不同 worktree 跑，固定開銷會不同；#298 改參數前後比較，要看得出是不是同一個條件
- 不另開檔案：寫進現有的 `events.jsonl`。每次 `generate` 本來就會記一行（步驟、耗時、模式），這行多加上面的欄位
  - 理由：事件記錄本來就是「每做一步追加一行」，重試、被擋重寫都會各記一行（AC-3 自然成立）；不用碰指紋鏈和 `responses/`
- 已經有 `responses/<kind>.json` 直接沿用、沒呼叫 AI 的：記 `usage: null, reused: true`（沒花 token；報告寫「沿用」、不算次數。原設計只記 `usage: null`，review 後補）
- 手動模式（貼回覆）：`usage: null`，報告寫「沒有記錄」（AC-4）
- `claude` 回的 JSON 壞掉或 `is_error`：照原本的錯誤處理，原始輸出存 `responses/<kind>.failed.txt`

### 2. 報告指令（AC-2）

擴充現有的 `stats` 指令（不另做新指令）：

```bash
qgen stats results/sets/s2-volunteer-0003          # 一套題組
qgen stats results/exams/<完整考卷>                 # 完整考卷：四段分開列，再加總
qgen stats results/sets/s2-volunteer-0003 --csv     # 輸出 CSV
```

畫面：

```
步驟         次數  輸入   快取寫  快取讀  輸出   估計費用  秒數
plan          1   …
script        2   …     （含 1 次被擋重寫）
blind         1   …
ai_review     2   …
合計          6   …
```

- 完整考卷：從考卷記的四段題組代號找回各段的 `events.jsonl`；組卷本身不呼叫 AI
- CSV 一行一次呼叫（時間、題組、步驟、第幾次、各種 token、費用、秒數、模型、prompt_hash、claude_version、claude_args），給 Marsen 用試算表比較

### 3. 說明（AC-6）

README 加一節「看出題花了多少」：指令、欄位意思、「估計費用是牌價估算，訂閱方案扣的是用量額度」。

## 不在這次（AC 範圍外）

實測發現每次 `claude -p` 有一大塊固定開銷，和題目無關：

| 呼叫方式（同一句很短的提示） | 輸入 token（含快取） | 估計費用 |
|---|---|---|
| 現在的做法 | 約 29,500 | $0.162 |
| 加 `--tools "" --strict-mcp-config --disable-slash-commands` | 約 4,600 | $0.032 |
| 再加 `--setting-sources ""` | 約 3,000 | $0.020 |

開銷來自 Claude Code 每次都帶上工具說明、MCP 工具、全域設定。出題工具只要 AI 回一段 JSON，用不到這些。估計每份完整考卷呼叫 AI 三、四十次，光這塊就約一百萬 token。

這是省 token 的做法，照 #295「不在這張」另開 PBI；先用這次的量測工具量出改前的數字，再改、再量，前後比較。

## 量測注意

- 用量是每次呼叫回覆裡附的，平行跑別的題組不會算進來
- 但提示快取會互相影響（別的呼叫先寫了快取，這次就變快取讀）：做前後比較（#298）時單獨跑
- 整台電腦、子代理的用量不在這裡，用 ccusage（讀 `~/.claude/projects/`）看

## 測試

- `claude_cli`：用假的 `claude`（`QG_CLAUDE_BIN` 指到測試腳本）回 JSON，確認取得回覆文字、記到用量；回壞 JSON、`is_error` 時照舊報錯
- `events`：`generate` 事件有用量欄位；沿用舊回覆、手動模式記 `null`
- `stats`：一套題組、完整考卷（四段加總）、CSV 欄位；舊的 `events.jsonl`（沒有用量）不壞，寫「沒有記錄」
- 原有測試全部通過

## 影響

- 只多記資料、多一個報告，不改出題結果、不改指紋鏈、不改 set.json（網站不受影響）
- 做在 `wip/295-token-usage`（從 `feat/278-full-paper` 開，跟 #287、#297 平行），做完併回 `feat/278-full-paper`

## 實作紀錄（2026-11-26）

- [x] `claude_cli.py`：加 `--output-format json`，從 `result` 取回覆再 `extract_json`；`is_error`、外層 JSON 壞掉、回覆文字取不到 JSON 都照原本丟 `ProviderError`，原始輸出存 `responses/<kind>.failed.txt`
- [x] 用量 `{input, cache_write, cache_read, output, cost_usd, model, api_seconds}` ＋ `prompt_hash`、`claude_version`、`claude_args` 記進 `events.jsonl` 的 generate 事件；沿用舊回覆、手動模式記 `usage: null`
- [x] `stats`：一套題組、完整考卷（各段分列＋整份合計）、`--csv`；舊的 `events.jsonl` 寫「沒有記錄」
- [x] README〈看出題花了多少〉
- [x] 測試：`tests/test_usage.py`（12 個）；假的 claude 改成照 `--output-format json` 回 JSON（`tests/fake_claude.py`），`fake` fixture 搬到 `tests/conftest.py` 讓兩個測試檔共用；全部 500 個通過

實際跑 `claude -p --output-format json`（Claude Code 2.1.332）記下的一筆：

```json
{"usage": {"input": 2, "cache_write": 17867, "cache_read": 9444, "output": 9, "cost_usd": 0.1450128, "model": "claude-opus-5-5", "api_seconds": 4.7},
 "claude_version": "2.1.332 (Claude Code)", "claude_args": ["-p", "--output-format", "json"]}
```

實作時的決定：

- **`api_seconds`** 取 `duration_api_ms`（API 本身花的時間）；畫面的「秒數」用事件原本就有的 `seconds`（含等待、舊事件也有），CSV 兩個都列
- **`model`** 取 `modelUsage` 的鍵；用了不只一個模型時照費用由大到小用 `+` 串起來
- **失敗的呼叫也記用量**：回覆不是合法 JSON、`is_error`、組裝失敗、重寫次數超過上限時，token 已經花了。用量掛在例外的 `event` 上（`ProviderError`、`AssembleError`、`RetryLimitError` → `StepError(event=…)`），runner 記失敗那一行時一起寫。外層 JSON 壞掉時 `usage: null`
- **`prompt_hash`** 沿用 `core/meta.prompt_hash(步驟, section)`（指示檔的指紋），手動模式也記；`claude_version` 每個 claude 執行檔查一次（同一次執行裡快取）
- **answer_fix 也記**：AI 審稿擋下後判斷問題在哪一邊會呼叫 AI，但這一步不經過 runner、原本沒有事件。改成在 `fix_answers` 裡記一行 `step: generate, kind: answer_fix`，不然完整考卷的總數會漏算。副作用：原本的 `stats`（整體統計）的 generate 次數會多算這幾次，這本來就是呼叫 AI
- **`stats` 加進不記事件的名單**（`SKIP`）：原本給題組資料夾跑 `stats` 會在那套題組留一行 `stats` 事件，看報告不該改資料
- **「次數」的備註**：同一步呼叫不只一次寫「含 N 次重做」，不分是驗證沒過、被審稿擋下還是 `run --force` 重做（要分就得讀 `meta.json` 的 `retries`，那裡 #297 正在改，這次不碰）；失敗另寫「N 次失敗」；一步裡有些次沒有用量寫「N 次沒有記錄」
- **完整考卷找段落**：先讀工作資料夾的 `exam.json`（`sections[].set_dir`），沒有再讀成品 `set.json`（`sections[].source_set_id`，到 `results/sets/` 找），不看考卷編號的格式（#287 會改）；找不到某段的題組資料夾就那段寫「沒有記錄」，其他段照算
- **`stats` 不給資料夾或給 sets 資料夾** 維持原本的整體統計；加 `--csv` 列出全部題組的每次呼叫

review 後補（2026-11-26，[review](../reviews/review-20261126-01.md) 建議 1–3）：

- [x] **次數只算真的呼叫 AI 的**：手動模式等人貼回覆的那一行（`code: 3`）不列、不算；手動模式貼回覆套用的那一行算一次（AI 是人去叫的，用量「沒有記錄」）
- [x] **沿用舊回覆另列**：`claude_cli.py` 讀到現成的 `responses/<kind>.json` 時事件記 `usage: null, reused: true`；報告不算次數、寫「N 次沿用舊回覆，沒呼叫 AI」，和「沒有記錄」分開；CSV 多一欄 `reused`，`attempt` 留空。手動模式讀回覆不標沿用（那就是人貼的這一次）
- [x] **完整考卷找段落**：`exam.json` 的 `set_dir` 不存在（在別的 worktree 合成、那邊清掉了）就退回 `results/sets/<同名>`；本機也沒有才寫「找不到」
- [x] 測試：`tests/test_usage.py` 補沿用、手動模式次數、路徑退回
