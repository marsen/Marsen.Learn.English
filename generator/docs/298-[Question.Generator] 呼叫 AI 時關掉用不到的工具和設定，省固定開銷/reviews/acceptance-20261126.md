# 驗收紀錄：[Question.Generator] 呼叫 AI 時關掉用不到的工具和設定，省固定開銷

**日期**：2026-11-26
**對象**：branch `feat/298-lean-claude-cli`
**依據**：marsen/Marsen.Backlog#298 驗收條件
**判級**：`build`，不寫 spec、不寫 design
**環境**：Claude Code 2.1.332，預設模型（改前改後都是 `claude-opus-5-5`）

## 改了什麼

`src/providers/text/claude_cli.py` 每次呼叫 `claude -p` 多加 `LEAN_ARGS`：

```
--tools "" --strict-mcp-config --disable-slash-commands --setting-sources ""
```

先用很短的提示實跑確認：四個參數在 2.1.332 都能用，`--output-format json` 的回覆格式不變（`result`、`usage`、`modelUsage`、`total_cost_usd`、`is_error` 都在），所以不用調整。

另外：`stats --csv` 的 `claude_args` 欄改用 `shlex.join`，空字串參數印成 `--tools ''`。用空白串起來的話會變成 `--tools  --strict-mcp-config`，看不出來 `--tools` 後面還有一個空值。

## 怎麼量

- 題組：`s1-car-0003`（Section 1），從 `qg-accept` 複製兩份到這個 worktree 的 `results/sets/`（沒有複製錄音）
- 兩次都跑 `run results/sets/s1-car-0003 --from plan --until ai_review --force --text claude`（只跑文字步驟，不錄音）
  - 改前：程式還沒改，17:24 開始（09:24Z）
  - 改後：改完程式，換一份新的複本，09:28Z 開始
- 量測時沒有跑別的出題。改前的第一次（15:01）在 script 那一步撞到 5 小時用量上限，那份就不用了，額度重置後拿新的複本從頭重跑
- 用量：`stats --csv`，附在 [usage-before.csv](usage-before.csv)、[usage-after.csv](usage-after.csv)。CSV 裡有幾行沒有 token 數，那是複製來的題組原本就有的舊事件（#295 之前，沒有記錄），比較時不算
- 費用單價是從 CSV 的 `cost_usd` 反推的（12 次呼叫完全吻合）：輸入 $4／百萬、快取寫 $8／百萬、快取讀 $0.2／百萬、輸出 $20／百萬
- 四步的指示檔指紋（`prompt_hash`）改前改後一樣，所以送出的 prompt 差別只在題組內容

## AC-2：用量

### 每次呼叫（同一步的第一次呼叫）

| 步驟 | 改前 輸入＋快取寫＋快取讀 | 改後 輸入＋快取寫＋快取讀 | 少了 | 改前 費用 | 改後 費用 |
|---|---|---|---|---|---|
| plan | 2 + 22,594 + 9,444 = 32,040 | 2 + 4,982 + 649 = 5,633 | 26,407 | $0.210 | $0.079 |
| script | 2 + 23,489 + 9,444 = 32,935 | 2 + 5,872 + 649 = 6,523 | 26,412 | $0.373 | $0.211 |
| blind | 2 + 22,063 + 9,444 = 31,509 | 2 + 4,470 + 649 = 5,121 | 26,388 | $0.189 | $0.044 |
| ai_review | 2 + 24,664 + 9,444 = 34,110 | 2 + 7,120 + 649 = 7,771 | 26,339 | $0.252 | $0.138 |
| **四步合計** | **130,594** | **25,048** | **105,546（−81%）** | **$1.025** | **$0.472（−54%）** |

- 每次呼叫固定少約 **26,400 個輸入 token**，四步都一樣，所以少掉的就是固定開銷，跟題目內容無關
- 改前每次呼叫的輸入平均 32,649 token，改後 6,262 token
- 只看輸入那部分的費用：改前每次平均 $0.188，改後約 $0.045，每次省約 **$0.14**（−76%）。少掉的大部分是快取寫（每次約 17,600 token × $8／百萬）
- 輸出 token 和這次改的東西無關：AI 寫的長度每次本來就不一樣（plan 1,390 → 1,953、script 9,170 → 8,181）。總費用省的比例（−54%）比輸入（−81%）少，是因為輸出的費用沒變
- 改前每次都要「寫」約 2.2 萬 token 的快取、只「讀」到 9,444。也就是說工具說明、設定那一大段每次幾乎都要重新寫快取，連續呼叫也省不到。改後要寫的只剩 prompt 本身

### 整套

| | 呼叫次數 | 輸入 | 快取寫 | 快取讀 | 輸出 | 估計費用 |
|---|---|---|---|---|---|---|
| 改前 | 4 | 8 | 92,810 | 37,776 | 13,736 | $1.025 |
| 改後 | 8 | 16 | 49,318 | 5,192 | 22,428 | $0.844 |

改後這次多呼叫了 4 次：script 的第一份稿子沒過 V 規則，重寫 1 次；AI 審稿擋下 2 次，各補答案（answer_fix）1 次，見下面 AC-3。就算呼叫次數多一倍，整套的輸入 token 還是從 130,594 降到 54,526（−58%），費用從 $1.025 降到 $0.844。拿同樣的 4 次呼叫來比是 $1.025 → $0.472。

照 issue 估：一份完整考卷呼叫三、四十次，每次少約 2.6 萬 token，一份考卷大約少 80～100 萬個輸入 token。

## AC-3：出題品質

| 項目 | 改前 | 改後 |
|---|---|---|
| plan | 一次成功 | 一次成功 |
| V 規則 | 第一份稿子就通過，0 擋 0 警示 | 第一份稿子 3 擋（V9 q04 沒有容易混淆的對應數字；V11 q02、q08 和前一題離太近），自動重寫 1 次後通過，0 擋 0 警示 |
| 盲答 | 1 項警示：B2 q06 還有可能的答案「small car」 | 1 項警示：B1 q07 盲答寫「comprehensive cover」，標準答案是「comprehensive」 |
| AI 審稿裁決程式示警 | w01 → ok（誤報） | w01 → ok（誤報） |
| AI 審稿發現 | 2 warn（都是 q05：地名沒拼字母；可接受答案「the Ashgrove Hotel」超過字數）、3 info | 2 warn（q05：可接受答案「the Hartwell Hotel」超過字數；q10：可接受單數「podcast」，對話說的是複數）、3 info |
| 結果 | 有疑慮，可以打包（兩個 warn 的分類是 `other`，不擋） | 被擋下（兩個 warn 的分類是 `ambiguity`）。自動補答案兩次還是有問題，停下來等人處理 |

**判斷：沒看到這次改動造成的退步（改前改後各只跑一次）。** 之後幾套用 `stats` 追蹤重寫次數和被擋比例。理由：

1. **兩次被抓到的是同一種問題**：plan 都把「the ＿ Hotel」列成可接受答案，超過兩個字的限制，兩次 AI 審稿都抓到了。差別在 AI 審稿把它歸成 `other`（改前，不擋）還是 `ambiguity`（改後，擋）。這是 AI 每次分類不一樣，也是 plan 本來就有的問題，跟這次改的參數無關（建議另開 PBI：plan 不要列加冠詞後超過字數的可接受答案；分類不一樣導致一次擋一次不擋，也值得看）
2. **V 規則沒過、要重寫，改前就會發生**：複製來的原題組（2026-11-25 用舊參數出的）`meta.json` 也記著 `retries.script: 1`。單看這一次比較，看不出改動讓重寫變多
3. **AI 看到的指示一樣**：四步的 `prompt_hash` 改前改後相同，模型相同（`claude-opus-5-5`）。差別只有拿掉工具說明、MCP、skill 和設定，出題用不到這些東西
4. **改前其實多帶了不相干的指示**：用同一個短提示問「context 裡有沒有 CLAUDE.md 的指示、有沒有工具可用」，改前回答「全域規則 — yes」（每次出題都帶著 Marsen 的全域 CLAUDE.md：Blog、PBI 流程、用中文回覆…），改後回答「NONE — no」。拿掉這些只會讓 AI 更專心在題目上

**限制**：改前改後各只跑一次。AI 每次寫的內容本來就不一樣，一次比較只能說「沒看到變差」，沒辦法證明「完全一樣」。之後出題時 `stats` 的重寫次數、被擋比例如果明顯變高，再回頭查。

## 要注意的地方

- `--setting-sources ""` 也不讀 `~/.claude/settings.json` 的 `model`（Marsen 設的是 `opus`）。量測時 Claude Code 的預設模型剛好也是 Opus，所以改前改後一樣。這個風險後來由〈追加：AI 設定由出題工具自己保管〉處理
- 呼叫時一樣在空的暫存資料夾執行，原本的隔離（盲答看不到答案）不變

## AC-1、AC-4

| AC | 結果 | 說明 |
|---|---|---|
| AC-1 呼叫時加上參數 | ✅ | `claude_cli.py` 的 `LEAN_ARGS`；`claude_args` 事件、CSV 都看得到 |
| AC-2 量改前改後 | ✅ | 見上；兩份 CSV 附在這個資料夾 |
| AC-3 品質同等 | ✅（有限制） | 見上，差異都列出來了 |
| AC-4 原有測試通過 | ✅ | `uv run pytest -q` 530 passed；`uv run ruff check .` All checks passed |

測試：
- `tests/fake_claude.py`：假的 claude 只認得出題工具會用的參數，`--tools ""`、`--setting-sources ""` 這種空字串值也收。參數打錯就結束碼 2，跟真的 claude 一樣
- `tests/test_auto.py`：新增「呼叫時關掉工具和設定」（檢查完整參數，兩個空字串值都在），另一條確認假 claude 遇到不認得的參數會失敗；原本帶 `--model` 的測試改成包含新參數
- `tests/test_usage.py`：事件、CSV 的 `claude_args` 改成新參數，CSV 的空字串值顯示成 `''`

README〈AI 回覆：自動或手動〉、〈看出題花了多少〉補上這些參數、原因，以及不讀設定檔的影響。

## 追加：AI 設定由出題工具自己保管（qgen.toml）

Marsen 同意的收尾：claude 照樣不讀任何設定檔（保留 `--setting-sources ""`），模型改由出題工具自己的設定決定，不靠 Claude Code 的預設模型。

- 新增 repo 根目錄 `qgen.toml`（進版控），`[ai] model = "opus"`
- `src/settings.py`：用 `tomllib` 讀，同一個檔案只讀一次。檔案不在、格式錯、沒寫 `model`（或是空字串、不是字串）都會丟 `ConfigError`，訊息說明要在 `qgen.toml` 填什麼。不寫預設值
- `claude_cli.py`：建立 claude 提供者時讀設定，設定有問題就在呼叫 AI 之前停下來，`generate`／`run` 的結束碼是 2。每次呼叫都帶 `--model <model>`，放在 `LEAN_ARGS` 後面；指令列的 `--model` 優先。指紋鏈的 `model` 原本記「claude-cli（預設模型）」，改成記這次帶的模型名稱
- 用量紀錄的 `claude_args` 會看到 `--model opus`
- 每一步覆寫：`[ai.steps.<步驟>]` 先預留位置。`load_ai_settings` 會讀出 `steps`、`ai_model(step)` 收 `step` 參數，但目前一律回全域 model；每一步的 model／effort 等下一張 PBI 做
- `doctor` 多一列「AI 設定（qgen.toml）」。設定缺了只標「提醒」，因為手動模式用不到
- `tomllib` 是 Python 3.11 才有的，`pyproject.toml` 的 `requires-python` 從 `>=3.10` 改成 `>=3.11`，`uv.lock` 跟著重新產生，只刪掉 3.10 專用的套件版本。`doctor` 的 Python 檢查也改成 3.11。專案的 `.venv` 本來就是 3.12
- 沒有重新量 token：只多一個參數，不影響固定開銷

測試（`uv run pytest -q` 542 passed，`uv run ruff check .` All checks passed）：
- `tests/test_settings.py`（新增）：repo 有 `qgen.toml` 而且有寫 model；能讀全域 model，預留的 `steps` 讀得出來；只讀一次；檔案不在、沒寫 model（5 種寫法）、格式錯都報錯
- `tests/test_auto.py`：指令最後帶 `--model <qgen.toml 的模型>`；不給 `--model` 時用 `qgen.toml` 的模型，給了就用指令列的，而且 `--model` 只出現一次；`qgen.toml` 不在時建立提供者就報錯，也沒有呼叫 claude；指紋鏈記的是 `qgen.toml` 的模型
- `tests/test_usage.py`：`claude_args` 的期望值加上 `--model`
- `tests/fake_claude.py`：本來就接受 `--model`，沒改

README 新增〈AI 設定（qgen.toml）〉一節；〈AI 回覆：自動或手動〉原本寫「不讀 settings.json 的 model，要指定用 --model」，改成「模型由 qgen.toml 決定」；`doctor` 那一列補上 AI 設定。
