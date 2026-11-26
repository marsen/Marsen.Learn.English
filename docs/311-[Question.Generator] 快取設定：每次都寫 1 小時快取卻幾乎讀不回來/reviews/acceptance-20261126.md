# 驗收紀錄：[Question.Generator] 快取設定：每次都寫 1 小時快取卻幾乎讀不回來

**日期**：2026-11-26
**對象**：branch `feat/311-cache`
**依據**：marsen/Marsen.Backlog#311 驗收條件
**判級**：`build`，不寫 spec、不寫 design
**環境**：Claude Code 2.1.332，`--model opus`（`claude-opus-5-5`），訂閱方案

## 結論

- 選定 `qgen.toml` `[ai] prompt_cache = "5m"`，另外把 claude 的工作目錄改成**每次同一個空資料夾**
- 查的時候發現真正讓快取讀不回來的原因：Claude Code 的系統提示裡有工作目錄路徑，出題工具每次都開一個新的隨機暫存資料夾，所以每次只讀得到系統提示最前面 649 token，後面約 1,800 token 的系統提示每次都重寫。改成固定資料夾後，每次讀 2,427 token
- 一套 S1 文字步驟（plan→ai_review）輸入那部分的估計費用：**現狀約 $0.44 → 約 $0.20**（−53～55%，照每套約 6 萬輸入 token 換算；連跑第 2 套的 plan 整段讀快取是同一套題組的假象，已扣掉）；快取讀取比例 9% → 33～36%
- 題組內容（user 訊息）每次不同，寫進快取的幾乎都讀不回來，連同一步重寫都讀不到（見 AC-1 第 4 點）。所以寫入價越低越好：5 分鐘是 1.25 倍、1 小時是 2 倍

## AC-1：控制快取的方式

### 查到什麼

官方文件（[env-vars](https://code.claude.com/docs/en/env-vars.md)、[prompt-caching](https://code.claude.com/docs/en/prompt-caching.md)）只寫了 `DISABLE_PROMPT_CACHING`；`ENABLE_PROMPT_CACHING_1H`、`FORCE_PROMPT_CACHING_5M` 在 2.1.108 的更新紀錄出現（[claude-code#48082](https://claudeissues.com/issue/48082-docs-prompt-caching-ttl-env-var-docs-omit-generic-1-hour-and-forced-5-minute-con)：文件漏寫）。`claude --help` 沒有快取相關參數。其餘從 claude 執行檔（2.1.332）裡的程式和設定說明讀出來：

決定時效的順序（`claude -p` 算「主對話」）：

1. `FORCE_PROMPT_CACHING_5M` 有值 → 5 分鐘
2. `CLAUDE_CODE_PROMPT_CACHE_TTL`（`"5m"`／`"1h"`）→ 照它（子代理、背景工作看 `CLAUDE_CODE_SUBAGENT_PROMPT_CACHE_TTL`）
3. 設定檔的 `promptCacheTtl`（`--setting-sources ""` 不讀設定檔，但 `--settings` 帶的會讀）
4. `ENABLE_PROMPT_CACHING_1H` → 1 小時
5. 都沒有：**訂閱方案在額度內 1 小時**，API key／Bedrock／Vertex 5 分鐘

`DISABLE_PROMPT_CACHING`（還有 `_OPUS`、`_SONNET`、`_HAIKU`、`_FABLE` 只關某個模型）：完全不加快取標記。另有 `CLAUDE_CODE_MESSAGES_PROMPT_CACHE_TTL=5m` 只把對話訊息那一段改 5 分鐘。

### 實測（短提示，`claude -p --output-format json` 加 #298 的四個參數和 `--model opus`）

`usage.cache_creation` 有 `ephemeral_5m_input_tokens`、`ephemeral_1h_input_tokens` 兩欄，看得出實際寫成哪一種。

| 設定 | 輸入 | 快取寫 | 寫成 | 快取讀 | 估計費用 |
|---|---|---|---|---|---|
| 沒設定（現狀） | 2 | 605 | 1h | 2,462 | $0.0055 |
| `FORCE_PROMPT_CACHING_5M=1` | 2 | 607 | 5m | 2,462 | $0.0037 |
| `CLAUDE_CODE_PROMPT_CACHE_TTL=5m` | 2 | 609 | 5m | 2,462 | $0.0037 |
| `CLAUDE_CODE_PROMPT_CACHE_TTL=1h` | 2 | 609 | 1h | 2,462 | $0.0056 |
| `DISABLE_PROMPT_CACHING=1`（2 次） | 3,058 | 0 | — | 0 | $0.0124 |

（每個 user 訊息加了一個隨機字串，確保有東西要寫；不加隨機字串時每個設定各跑 2 次，都整段讀快取，看不出時效。）

1. 三種控制都照文件／程式的說法生效：`5m`、`1h` 寫入時效對得上；`off` 什麼都不寫也不讀
2. 寫入單價（從 `cost_usd` 反推）：5 分鐘 $5／百萬（一般輸入 1.25 倍）、1 小時 $8／百萬（2 倍）、讀 $0.2／百萬
3. 不同時效寫的快取可以互相讀（1 小時寫的、5 分鐘的呼叫讀得到）
4. **工作目錄會改變系統提示**：在同一個資料夾連跑，第二次讀 3,056 token（整個系統提示加 user 訊息）；換一個新的空資料夾跑，只讀得到 649 token，寫 2,400 多。出題工具原本每次呼叫都開新的暫存資料夾（`tempfile.TemporaryDirectory`），所以 #298、#308 看到的「每次只讀 649」就是這個原因
5. 同一份 prompt 後面多接一段（例如重寫時把問題清單接在後面），前面一樣的部分也讀不到：Claude Code 把整個 user 訊息當一個區塊，快取只在區塊結尾比對。實測 script 重寫那次（prompt 比第一次多了問題清單）只讀到系統提示那段

## AC-2：同一套題組實測

### 怎麼量

- 題組 `s1-car-0003`（和 #298 同一套），從 `qg-accept` 複製（不含錄音），每次一份新複本放 `results/measure-311/<設定>/`
- 每次 `run <題組> --from plan --until ai_review --force --text claude`；`qgen.toml` 換設定，其他不動
- 用量 `stats --csv`，附在這個資料夾。CSV 開頭幾行沒有 token 數的是複製來的舊事件（2026-11-25），比較時不算；以下只算 2026-11-26 的呼叫
- 順序：`off`（12:18Z）→ `5m`（12:23Z）→ 沒設定（12:30Z）→ `5m`＋固定資料夾連跑兩套（14:23Z、14:27Z）。前三次用的還是隨機暫存資料夾。三套之間隔超過 5 分鐘、plan prompt 每次一樣，所以 `5m`、`off` 不會吃到前一次寫的快取；沒設定那次 plan 也沒讀到 `5m` 那次的（`5m` 已過期，而且資料夾不同）
- 量測時沒有跑別的出題

### 每一步第一次呼叫（輸入／快取寫／快取讀）

| 步驟 | 沒設定（1h，現狀） | `5m` | `off` | `5m`＋固定資料夾（第 1 套） |
|---|---|---|---|---|
| plan | 2 / 4,979 / 649 | 2 / 4,982 / 649 | 5,671 / 0 / 0 | 2 / 4,970 / 649（換資料夾後第一次，還沒有快取） |
| script | 2 / 5,873 / 649 | 2 / 5,865 / 649 | 6,533 / 0 / 0 | 2 / 4,113 / 2,427 |
| blind | 2 / 4,503 / 649 | 2 / 4,513 / 649 | 5,188 / 0 / 0 | 2 / 2,612 / 2,427 |
| ai_review | 2 / 7,221 / 649 | 2 / 7,194 / 649 | 7,837 / 0 / 0 | 2 / 5,241 / 2,427 |

### 整套

| 設定 | 呼叫 | 輸入 | 快取寫 | 快取讀 | 輸出 | 快取讀比例 | 輸入那部分估計費用 | 每百萬輸入平均 | 總估計費用 |
|---|---|---|---|---|---|---|---|---|---|
| 沒設定（1h，現狀） | 9 | 18 | 58,158 | 5,841 | 26,229 | 9.1% | **$0.467** | $7.29 | $0.991 |
| `5m` | 8 | 16 | 49,503 | 5,192 | 20,533 | 9.5% | $0.249 | $4.54 | $0.659 |
| `off` | 9 | 64,164 | 0 | 0 | 26,587 | 0% | $0.257 | $4.00 | $0.788 |
| `5m`＋固定資料夾，第 1 套 | 8 | 16 | 35,551 | 17,638 | 22,556 | 33.2% | $0.181 | $3.41 | $0.632 |
| `5m`＋固定資料夾，第 2 套 | 8 | 16 | 31,536 | 22,608 | 21,745 | 41.7%（不算 plan 假象 35.8%） | $0.162（不算假象 $0.178） | $3.00（$3.28） | $0.597 |

- 「輸入那部分估計費用」= 輸入 × $4 + 快取寫 × $5 或 $8 + 快取讀 × $0.2（每百萬）。輸出的費用跟快取無關，每次 AI 寫的長度不一樣（20k～27k），所以總費用要看輸入那部分才比得出來；呼叫次數也不同（重寫、補答案次數每次不一樣），所以另列「每百萬輸入平均」
- **每套省多少**（照每套約 6 萬輸入 token 換算）：現狀約 $0.44；`off` 約 $0.24（−45%）；`5m` 約 $0.27（−38%）；`5m`＋固定資料夾約 $0.20（第 1 套 $3.41／百萬 → $0.205，−53%；第 2 套扣掉 plan 假象 $3.28／百萬 → $0.197，−55%）
- `5m` 但工作目錄隨機時，比 `off` 還貴一點：讀得回來的只有 9.5%，寫入又多付 25%。要讀得到 21% 以上 `5m` 才划算（5 − 4.8 × 讀取比例 < 4），固定資料夾後是 33～36%
- **連續跑兩套時讀回來多少**：第 2 套除了 plan，每次呼叫都讀 2,427 token（系統提示），沒有比第 1 套多讀到題組內容；第 2 套的 plan 整段讀快取（5,619）是因為兩份複本是同一套題組、plan prompt 完全一樣，正常出不同題組不會發生，上表另外算了不含這個的數字
- 5 分鐘沒有過期問題：同一套裡相鄰兩次呼叫最多隔約 2～3 分鐘（script 寫稿最久），每次讀都會重新計時；第 1 套 plan 之後每一次都讀到了。兩套之間隔不到 1 分鐘，也讀到了

### 出題品質

快取設定不改送出的文字，只影響計價，品質不會因此變。各次的結果和 #298 看到的差不多，差異是 AI 每次寫的內容不同：

| 設定 | V 規則第一份稿子 | 重寫 | AI 審稿 |
|---|---|---|---|
| `off` | 有擋，重寫 1 次後通過 | 審稿後重寫對話 1 次、補答案 1 次 | 沒有停下來（可以打包） |
| `5m` | 有擋，重寫 1 次後通過 | 補答案 2 次 | 擋下，等人處理 |
| 沒設定 | 有擋，重寫 1 次後通過 | 審稿後重寫對話 1 次、補答案 1 次 | 沒有停下來（可以打包） |
| 固定資料夾第 1 套 | 一次過 | 審稿後重寫對話 1 次、補答案 1 次 | 沒有停下來（可以打包） |
| 固定資料夾第 2 套 | 有擋，重寫 1 次後通過 | 補答案 2 次 | 擋下，等人處理 |

### 用量上限

第一次連跑兩套時（12:35Z，還是隨機資料夾）在第 1 套的 AI 審稿撞到 5 小時用量上限，那兩份作廢（`usage-5m-aborted.csv`，前 4 次呼叫的數字和 `5m` 那次一致）。額度重置後（14:20Z）加上固定資料夾的修改，拿新的複本重跑兩套。

呼叫總數：完整流程 5 次（off、5m、沒設定、連跑 2 套）共 42 次呼叫，加上作廢的 4 次和 1 次撞上限；短提示 19 次（不到 1,000 token）。#298 那次是 3 套（含 1 套作廢），約 3 倍以內。

## AC-3：選定設定

**`[ai] prompt_cache = "5m"`，加上每次同一個空的工作目錄。**

理由：

1. 讀得回來的只有系統提示；題組內容寫進去幾乎不會再用到，寫入價越低越好。5 分鐘寫入價是 1 小時的 62%
2. 不選 `off`：固定資料夾後每次讀 2,427 token，`off` 會把這段也變全價。實測 `5m`＋固定資料夾每百萬輸入平均 $3.3～3.4，`off` $4.00
3. 不選 `1h`：讀得回來的那段每一兩分鐘就會被下一次呼叫讀到，用不到 1 小時；1 小時只對「斷斷續續、間隔超過 5 分鐘出題」有用，那時多讀到的也只有系統提示（每次約 $0.0093），抵不過每次寫入多付的 60%
4. #308 §2b 如果把固定指示搬進系統提示，讀得回來的會變多，5 分鐘一樣適用（同一步、同一 section 的呼叫在幾分鐘內就會出現）

做法：

- `src/settings.py`：`prompt_cache` 選填，只收 `"5m"`、`"1h"`、`"off"`，其他值 `ConfigError`；沒寫是 `None`。啟動時讀一次（跟 `model` 一起）
- `src/providers/text/claude_cli.py`：
  - `5m`／`1h` → `CLAUDE_CODE_PROMPT_CACHE_TTL`；`off` → `DISABLE_PROMPT_CACHING=1`。不用 `FORCE_PROMPT_CACHING_5M`，因為只能設 5 分鐘
  - 有設定時，先拿掉從外面繼承的其他快取環境變數（`FORCE_PROMPT_CACHING_5M` 優先順序比較高，留著會蓋過 `qgen.toml`），只改給 claude 的那份環境
  - 沒設定就不動環境變數（照現狀）
  - 工作目錄改成固定的 `<系統暫存區>/qgen-claude-empty`；裡面有東西就不用它，改回一次性的暫存資料夾（隔離優先，盲答看不到答案的保證不變）。claude 已經關掉所有工具，不會在裡面寫檔
- 用量紀錄：事件多 `claude_env`（這次帶的環境變數，沒帶是 `{}`），`usage` 多 `cache_write_5m`、`cache_write_1h`（claude 回報實際寫成哪一種）。`stats --csv` 最後多這三欄（加在最後，原本的欄位順序不變）
- `doctor` 的「AI 設定（qgen.toml）」一列顯示提示快取設定

決定紀錄（團隊自行決定，Marsen 可推翻）：

1. 固定工作目錄不在 issue 原本的範圍，但不改它，快取時效怎麼選都只差寫入價，讀不回來的問題還在；改動只在呼叫 claude 的地方，所以一起做
2. 指紋鏈（meta 的 stage）不記快取設定：快取只影響計價，不影響產出
3. 指令列沒有加覆寫參數（YAGNI）

## AC-4：測試、README

- `uv run pytest -q`：570 passed；`uv run ruff check .`：All checks passed
- `tests/fake_claude.py`：log 記下名稱含 `PROMPT_CACH` 的環境變數；用量的 `cache_creation` 跟著環境變數分 5 分鐘／1 小時
- `tests/test_auto.py`：`5m`、`1h`、`off`、沒設定四種，檢查 claude 收到的環境變數（外面設了 `FORCE_PROMPT_CACHING_5M`、`DISABLE_PROMPT_CACHING_OPUS` 時，有設定就只剩 `qgen.toml` 那一個，沒設定照原樣繼承），參數不變、自己的環境沒被改；值寫錯時建立提供者就報錯、不呼叫 claude；連續兩次呼叫用同一個空資料夾，資料夾有東西就改用別的空資料夾
- `tests/test_settings.py`：`prompt_cache` 選填、三個值讀得出來，6 種錯的寫法報錯
- `tests/test_usage.py`：事件的 `claude_env`、`usage` 的 `cache_write_5m`／`cache_write_1h`、CSV 的三個新欄
- README〈AI 設定（qgen.toml）〉：`prompt_cache` 的值、對應的環境變數、行為、寫入價、為什麼選 `5m`；〈AI 回覆：自動或手動〉：固定空資料夾和原因；〈看出題花了多少〉：CSV 新欄

## 限制

- 每個設定只跑 1 套（固定資料夾 2 套），AI 每次寫的長度、重寫次數不同，所以用「每百萬輸入平均」比較；快取讀寫的 token 數本身很穩定（每次讀 649 或 2,427，跟設定一致）
- 估計費用是牌價。訂閱額度怎麼算快取寫入、讀取官方沒公開，省多少額度不一定等於省多少錢；但不管怎麼算，固定資料夾後少寫了 1,800 token × 每次呼叫，快取寫的 token 總數從 58,158 降到 31,536～35,551
- Claude Code 升級後，環境變數名稱或優先順序可能變；`stats --csv` 的 `cache_write_5m`、`cache_write_1h` 看得出實際寫成哪一種，變了會發現

## 附件

| 檔案 | 內容 |
|---|---|
| `usage-1h-default.csv` | 沒設定（現狀，1 小時） |
| `usage-5m.csv` | `prompt_cache = "5m"`，隨機資料夾 |
| `usage-off.csv` | `prompt_cache = "off"` |
| `usage-5m-fixedcwd-1.csv`、`usage-5m-fixedcwd-2.csv` | `5m`＋固定資料夾，連跑兩套 |
| `usage-5m-aborted.csv` | 撞到 5 小時上限作廢的那次（`5m`，隨機資料夾） |

## 追加：不存對話紀錄（`--no-session-persistence`）

Marsen 同意的追加：`claude -p` 預設會把每次對話存成 `~/.claude/projects/<工作目錄>/<session>.jsonl`。出題用不到：回覆已存在題組的 `responses/`，用量記在 `events.jsonl`，也從不接續（resume）對話。

- `claude_cli.py` 的固定參數 `LEAN_ARGS` 加上 `--no-session-persistence`（和 #298 那四個放一起），用量紀錄的 `claude_args` 看得到
- `tests/fake_claude.py` 接受這個參數；`tests/test_auto.py`、`tests/test_usage.py` 的期望參數補上，另外確認有帶
- 實跑 1 次（2026-11-26 14:49Z，在固定空資料夾，帶全部參數、`CLAUDE_CODE_PROMPT_CACHE_TTL=5m`、`--model opus`，短提示）：結束碼 0，`result` 是 `{"ok":true}`、`is_error` false；`usage` 正常（輸入 2、快取寫 2,431（全部 5 分鐘）、快取讀 649），`total_cost_usd` 有值
- 跑前跑後比對 `~/.claude/projects/`：底下的資料夾清單、所有 `*.jsonl` 清單都沒有變化（沒有新增資料夾或 jsonl）。固定空資料夾裡也還是空的
- 前面量測時（還沒加這個參數）已經在 `~/.claude/projects/-private-var-folders-…-T-qgen-claude-empty/` 留下對話紀錄，那是舊的，不影響之後
- `uv run pytest -q` 574 passed；`uv run ruff check .` All checks passed
- README〈AI 回覆：自動或手動〉補上這個參數和原因
