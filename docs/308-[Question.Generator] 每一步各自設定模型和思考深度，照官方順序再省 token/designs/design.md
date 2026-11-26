# Design: 每一步各自設定模型和思考深度，照官方順序再省 token

**來源**：marsen/Marsen.Backlog#308 驗收條件（判級 `build`：不寫 spec，要寫 design）
**日期**：2026-11-26
**前一張**：#298（`LEAN_ARGS`、`qgen.toml` 全域模型）。驗收紀錄 `docs/298-*/reviews/acceptance-20261126.md`

| AC | 內容（摘要） |
|---|---|
| AC-1 | `qgen.toml` 每一步設定 model、effort，沒設用 `[ai]` 全域；啟動讀一次，每次呼叫帶參數 |
| AC-2 | 換掉 Claude Code 系統提示（`--system-prompt`），量省多少、品質是否同等 |
| AC-3 | 回 JSON 的步驟用結構化輸出（`--json-schema`），量格式錯誤重試是否變少 |
| AC-4 | 每一步試 effort，記下選定值和理由 |
| AC-5 | 最後才換模型（先試盲答、補答案）；寫稿、AI 審稿沒有證據不換 |
| AC-6 | 每個改動用 #295 量「完成一套的總成本」和品質訊號，一次改一件，結果寫進驗收紀錄 |
| AC-7 | 固定指示在前、每套不同的內容在後，讓快取吃得到，量快取讀取比例 |
| AC-8 | 原有測試全過；README 說明怎麼設定每一步 |

Marsen 的決定（issue 留言 2026-11-26）：3 套（S1、S2、S3 各一）× 每個設定 2 次；順序 系統提示 → 結構化輸出 → effort／模型；只有盲答、補答案可以降級，規劃、寫稿、AI 審稿維持 Opus；品質標準用建議值（V 規則一次過比例不降、AI 審稿結論不變差、盲答全對），最後選定的設定 Marsen 試聽一套。

---

## 實跑確認（2026-11-26，Claude Code 2.1.332，`claude-opus-5-5`）

在空的暫存資料夾、帶 #298 的 `LEAN_ARGS` 和 `--model opus`，提示是一行 `Reply with exactly: {"ok":true}`：

| 呼叫 | 輸入 | 快取寫 | 快取讀 | 合計輸入 | 估計費用 |
|---|---|---|---|---|---|
| 現在（Claude Code 系統提示） | 2 | 2,447 | 649 | **3,098** | $0.0199 |
| `--system-prompt "Reply with JSON only."` | 2 | 633 | 0 | **635** | $0.0053 |
| 再加 `--json-schema`（2 個欄位的小 schema）、`--effort low` | 2 | 1,152 | 0 | 1,154 | $0.0107 |

- **換系統提示後每次呼叫固定開銷從約 3,100 降到約 640 token，少約 2,460 token，每次約省 $0.015**（快取寫 $8／百萬）。剩下約 600 token 是 Claude Code 自己加的，換不掉
- #298 之後每次呼叫輸入約 5,100～7,800，系統提示占約 3,100（四成到六成），其餘是我們的指示檔和題組內容。issue 寫「大部分是系統提示」不完全對：對 script、ai_review 是不到一半
- 一套 S1 文字步驟約 8 次呼叫 → 省約 $0.12（#298 改後那次是 $0.84，約 −14%）；一份完整考卷 30～40 次呼叫 → 省約 $0.45～0.6
- **`--json-schema` 的回覆**：`result` 仍是 JSON 字串，另外多一個已解析好的 `structured_output` 欄位；`stop_reason: "tool_use"`、`num_turns: 2`（Claude Code 用一個工具收結構化輸出）。輸入多了約 520 token（工具定義），schema 越大越多
- **`--effort`**：不認得的值（例如 `bogus`）**不會報錯**，只在 stderr 印警告、照預設跑，照樣花錢。所以設定檔要自己檢查。有沒有真的生效，這幾次短提示看不出來（`thinkingTokens` 都是 0），列為 T3 先驗證
- **`--system-prompt-file <檔案>`** 可用（`--help` 只在 `--bare` 說明裡提到）。檔案不存在時直接報錯、不呼叫 API
- 快取時效：Claude Code 把輸入一律寫成 **1 小時快取**（`ephemeral_1h_input_tokens`），寫入價是一般輸入的 2 倍。也就是每套不同的題組內容每次都付 2 倍價，幾乎不會被讀回。見〈待釐清〉第 1 條
- 官方快取規則（claude-api skill `shared/prompt-caching.md`）：只在「斷點」位置比對前綴，一整段 user 訊息是一個區塊，前面一半一樣也讀不到。Opus 5.5、Sonnet 5.5、Haiku 5.5 最少 512 token 才會快取

另外查了 qg-accept 的 9 套題組：69 次自動呼叫沒有任何一個 `responses/*.failed.txt`；3 次 `generate` 失敗是同一秒同時啟動、4 秒就結束，不是格式錯。**格式錯誤本來就幾乎沒有。**

---

## 內容

### 1. 每一步的設定（AC-1）

`qgen.toml`：

```toml
[ai]
model = "opus"            # 必填：全域模型
# effort = "medium"       # 選填：全域 effort；不寫就不帶 --effort（用模型預設，Opus 5.5 是 medium）

[ai.steps.blind]          # 選填：每一步覆寫，沒寫的欄位用 [ai]
model = "claude-sonnet-5-5"
effort = "low"
```

- 步驟名稱：`plan`、`script`、`blind`、`ai_review`、`answer_fix`（`AI_STEPS` 加上 `answer_fix`）。寫錯名稱（例如 `[ai.steps.blnd]`）→ `ConfigError`，不默默無效
- `effort` 只收 `low`、`medium`、`high`、`xhigh`、`max`，其他值 → `ConfigError`。原因：claude 收到不認得的值只會警告、照預設跑（實跑確認）
- `model` 是非空字串，不檢查名稱（別名、完整名稱都讓 claude 處理；打錯 claude 會報錯，現有錯誤處理就接得住）
- 不寫預設值：`effort` 沒寫就不帶 `--effort`，意思明確是「用模型預設」，不是程式猜一個
- `src/settings.py`：`load_ai_settings` 在讀檔時就檢查全部步驟（一次報完）；新增 `step_settings(step) -> {"model": str, "effort": str | None}`，`ai_model(step)` 改成回 `step_settings(step)["model"]`
- 指令列 `--model` 仍然優先，而且蓋過**所有**步驟（臨時全部換一個模型用）。不加指令列 `--effort`（YAGNI）
- 手動模式不讀這些設定（和現在一樣，`qgen.toml` 缺了也能跑）

**怎麼記進用量紀錄**：

- `claude_args` 本來就記每次呼叫的參數：會看到這一步的 `--model`、`--effort`（沒設就沒有）。`stats --csv` 的 `claude_args` 欄就能分出設定，不加新欄
- `usage.model` 記 claude 回報實際用的模型（已有）
- 新增 `usage.turns`（回覆的 `num_turns`）：結構化輸出時正常是 2，大於 2 代表 claude 內部重試（AC-3 要看）。CSV 加一欄 `turns`
- 指紋鏈：`stamp` 的 stage 資訊加 `effort`（和 `model` 一樣只記錄，不參與過期判斷）
- `--system-prompt-file`、`--json-schema` 的值太長或是暫存路徑，`claude_args` 記成固定字樣：`--system-prompt-file system.md`、`--json-schema <schema 檔相對路徑>`。系統提示內容的指紋由 `prompt_hash`（指示檔）涵蓋，最小系統提示是程式裡的常數，改它會改 `claude_args` 的字樣（見 §2）

### 2. 換系統提示（AC-2、AC-7）

分兩小步，各自量：

**2a. 最小系統提示**（只動 `claude_cli.py`）

每次呼叫加 `--system-prompt-file <暫存資料夾>/system.md`，內容是固定一段：

```
You are one step of a program that writes IELTS-style listening practice material.
The user message contains the whole task. Follow it exactly.
Reply with exactly one JSON object as the task specifies: no code fences, no commentary.
```

- 不保留 Claude Code 原本系統提示的任何內容：那些是寫程式、用工具、環境資訊、記憶路徑的說明，出題用不到（#298 已關掉工具和設定檔）。日期、工作目錄也不需要
- 指示檔本來就整份在 user 訊息裡，2a 不動指示檔，所以 `prompt_hash` 不變，前後比較只差系統提示
- 系統提示內容改版時，`claude_args` 字樣改成 `system.v2.md` 之類，量測才分得出來
- 用 `--system-prompt-file`（不是 `--system-prompt <字串>`）：2b 的系統提示有幾千字，放參數列不好記也不好看

**2b. 固定指示放系統提示，讓快取吃得到**（動指示檔）

快取只在斷點比對，user 訊息是一整塊：只要題組內容不同，整段都讀不到。所以「固定指示在前」要真的有用，固定的部分必須放進**系統提示**（Claude Code 會在系統提示後面放斷點，實跑時看到的 649 token 快取讀就是它）。

- 每個指示檔（14 個 `prompt*.md`）重排成：固定部分（任務說明、評分規則、要檢查什麼、輸出格式、規則）在前，一行分隔標記 `<!-- per-set input -->`，每套不同的部分（`{{…}}` 填的題目、對話、答案、示警）在後
- 固定部分不能有 `{{變數}}`。plan 規則裡的 `{{PHONE_PREFIX}}`、`{{EMAIL_DOMAIN}}`、`{{BLACKLIST}}` 跟國家走，改成規則寫「用下面 Inputs 給的前綴／網域／禁用名單」，值放到分隔線後面
- `prompt_kit` 新增 `split_prompt(text) -> (fixed, data)`：有標記就切開，沒有標記 fixed 是空字串
- claude 提供者：系統提示 = 2a 那段 + 空行 + fixed；stdin = data（＋ `feedback.md`，跟現在一樣接在最後）
- **手動模式不受影響**：`prompts/<步驟>.md` 寫 fixed + 空行 + data（拿掉標記），一樣是一份完整、可以交給任何 AI 的指示
- `answer_fix` 自己組 prompt、自己呼叫提供者，同樣走 `split_prompt`
- 快取怎麼吃到：同一步、同一個 section（同一個指示檔）、同一個模型、同一個 effort 的固定部分，一小時內第二次呼叫起都是快取讀。實際會讀到的情況：寫稿重寫、AI 審稿第二三次、補答案第二次；一小時內連續出同一個 section 的題組；同一套重跑
- 代價：指示檔重排會改 `prompt_hash`，**所有舊題組會顯示過期**（#304 的設計就是這樣）。也是改了 AI 看到的文字，可能影響品質，所以 2b 自己一個量測階段
- 預估省的不多：每步固定部分約 600～1,700 token，一套 S1 約 1～3 萬 token 從快取寫（$8）變快取讀（$0.2），約省 $0.01～0.05（1～5%）。AC-7 要量的是快取讀取比例，數字照實寫

開始 2b 之前先驗證（T6 第一步）：用兩個不同的短 user 訊息、同一個超過 512 token 的系統提示連跑 2 次，第二次要看到快取讀 ≈ 系統提示的 token 數。**看不到就不做 2b**（Claude Code 沒在自訂系統提示後放斷點），驗收紀錄寫明原因，AC-7 以「量到快取讀取比例、證明這條路走不通」結案。

### 3. 結構化輸出（AC-3）

- **哪些步驟**：五個都回 JSON：`plan`、`script`、`blind`、`ai_review`、`answer_fix`
- **schema 從哪來**：現在沒有 AI 回覆的 schema（`schema/` 只有 set、exam 的成品格式），回覆格式只寫在每個指示檔的〈What you must produce〉範例裡，由各步驟的 `assemble` 檢查。新增 `src/steps/<步驟>/response.schema.json`，section 不同格式的加 `response.s<N>.schema.json`，找檔規則和 `prompt_file` 一樣（`prompt_kit.step_schema_file`，沒有專用檔就用 `response.schema.json`）
- schema 只寫**形狀**：必填欄位、型別、列舉值（`confidence`、`severity`、`category`、`ruling`、`fix_in`、`accent`…），選填欄位（例如 plan 的 `wrong_value`）不列必填。不寫 `additionalProperties: false`，語意檢查仍交給 `assemble`。指示檔的範例不刪（手動模式要看）
- 傳法：`--json-schema '<schema JSON 字串>'`（壓成一行）
- **讀回覆**：`structured_output` 是 dict 就用它；沒有（舊版 claude、或沒帶 schema）就照原本 `extract_json(result)`；兩個都取不到才照原本存 `.failed.txt`、丟 `ProviderError`。`is_error`（含 claude 內部重試結構化輸出仍失敗）照原本處理
- 量什麼：格式失敗次數（`.failed.txt`、`ProviderError`）、`assemble` 丟的格式錯（`AssembleError`）、`turns > 2` 的次數；成本多多少（每次約 +500 token 以上的工具定義）
- 預期：現在格式錯幾乎是 0，結構化輸出在 Opus 上大概只會增加成本。**通過門檻見 §4；沒通過就把這一步的程式拿掉（revert），驗收紀錄寫「量過、不採用」**。如果 §4 第 5 階段換成 Sonnet／Haiku 後出現格式錯，再針對那一步重新評估

### 4. 量測計畫（AC-4、AC-5、AC-6）

**題組**（從 qg-accept 複製，不含錄音）：

| Section | 題組 | 理由 |
|---|---|---|
| S1 | `s1-car-0003` | 和 #298 同一套，接得上前面的數字 |
| S2 | `s2-volunteer-0003` | qg-accept 裡最新的 S2 |
| S3 | `s3-study-0002` | qg-accept 裡最新的 S3 |

**每一次怎麼跑**

- 完整文字流程（階段 0～3）：複製一份新的題組到 `results/sets/<id>`，`uv run python -m src run results/sets/<id> --from plan --until ai_review --force --text claude`（骨架 draw 不重抽，三套題目結構固定；重寫、補答案照平常自動跑）。跑完把整個資料夾搬到 `results/measure-308/<階段>/<id>-<第幾次>/`（`results/` 本來就不進版控），再複製下一份
- 只換盲答／補答案的階段（4、5）：用階段 3 定案設定跑出來的第 1 次結果當**凍結輸入**（plan、script 固定），`run ... --from blind --until ai_review --force`。盲答答錯會影響 AI 審稿、可能觸發補答案或重寫，所以要跑到 ai_review 才算得到總成本
- 補答案只有被 AI 審稿擋下才會跑，次數不夠：另外把前面各階段出現過的 `prompts/answer_fix.md` 收集起來（`answer_fix.md` 已經存檔），用同樣的參數直接送 `claude -p` 重播，每個設定每份 2 次，比對 `fix_in` 和 `add` 跟 Opus 的結果是否一樣
- 順序固定：S1#1 → S2#1 → S3#1 → S1#2 → S2#2 → S3#2，每個階段一樣（快取會互相影響，順序一樣才能比）。量測時不跑別的出題
- 一個階段要在同一個 5 小時額度內跑完；中途撞到上限，那一次作廢，額度重置後拿新的複本重跑（#298 的做法）

**階段**（一次改一件，每階段和「上一個採用的階段」比）：

| 階段 | 改什麼 | 跑法 | 次數 |
|---|---|---|---|
| 0 基準 | 只有 T1、T2（每步設定，沒設，行為等於現在） | 完整 | 3 × 2 |
| 1a 最小系統提示 | §2a | 完整 | 3 × 2 |
| 1b 固定指示進系統提示 | §2b（T6 驗證通過才做） | 完整 | 3 × 2 |
| 2 結構化輸出 | §3 | 完整 | 3 × 2 |
| 3 盲答／補答案降 effort | 先跑對照組（凍結輸入、定案設定）3 × 2，再跑 `blind`、`answer_fix` 都 `effort = "low"` 3 × 2；low 沒過就維持預設 medium，不往上試 | 從 blind | 3 × 2 × 2 |
| 4 盲答／補答案換模型 | `claude-sonnet-5-5`、`claude-haiku-5-5` 各 3 × 2，effort 用階段 3 選定的值（只換模型一件事） | 從 blind | 3 × 2 × 2 |

規劃、寫稿、AI 審稿的 effort、模型這張不動（Marsen 決定），維持 Opus 5.5 預設 medium；AC-4 對這三步的紀錄寫「維持 medium，理由：品質關卡，Marsen 決定不降」。

**每一階段的比較欄位**（量測腳本從每次的 `events.jsonl`、`meta.json`、`check.json`、審稿報告算）：

| 欄位 | 怎麼算 |
|---|---|
| 完成一套的總 token | 這一次所有 `generate` 事件（含重寫、補答案、失敗）的 輸入＋快取寫＋快取讀＋輸出 |
| 完成一套的費用 | 同上的 `cost_usd` 合計；也列每步的呼叫次數、平均輸入 |
| 快取讀取比例（AC-7） | 快取讀 ÷（輸入＋快取寫＋快取讀） |
| V 規則一次過 | 這一次第一個 `validate` 事件 `block == 0` |
| AI 審稿結論 | 最後狀態分三級：通過（pass）> 有疑慮可打包（needs_human）> 擋下停住（gate 有東西、自動補答案／重寫後還是擋） |
| 盲答全對 | 沒有 B1（`blind-compare` 的答錯或沒答）；階段 3、4 用凍結輸入，對照組兩次都答錯的題不算（那是題目本身的問題） |
| 格式失敗 | `.failed.txt`、`ProviderError`、`AssembleError`、`turns > 2` 的次數 |

**通過門檻**（品質三條都要過，再看成本）：

1. V 規則一次過的次數 ≥ 對照
2. 擋下停住的次數 ≤ 對照，而且三級加總分數（2／1／0）≥ 對照
3. 盲答全對的次數 ≥ 對照；階段 3、4 是逐題比：對照組答對的題，新設定兩次都要答對
4. 成本：每套平均費用比對照低才採用。結構化輸出另外：格式失敗比對照少也算有好處；兩邊都是 0 而且成本變高 → 不採用
5. 補答案重播：`fix_in` 全部和 Opus 一樣；`add` 的寫法可以不同，但不能多出 `_allowed` 會擋掉的寫法以外的錯答案（由程式 `_allowed` 判）

**雜訊**：每個設定只有 6 次，一條品質門檻只差 1 次時不直接判失敗，三套各多跑 1 次（變成 9 次）再比比例。還是比較差就不採用。#298 已經看過 AI 審稿同一個問題一次歸 `other` 一次歸 `ambiguity`，單次差異不當證據。

**預估花費**（牌價估計值，訂閱方案實際扣的是額度）：

| 項目 | 次數 | 每次 | 小計 |
|---|---|---|---|
| 階段 0 | 6 完整 | ~$1.0（S1 #298 改後 $0.84；S2、S3 指示檔較長、重寫較多，抓 $1.0～1.2） | ~$6 |
| 階段 1a、1b | 12 完整 | ~$0.9 | ~$11 |
| 階段 2 | 6 完整 | ~$0.95 | ~$6 |
| 階段 3 | 12 從 blind | ~$0.3（盲答 $0.04 + AI 審稿 $0.13～0.25 + 偶爾補答案） | ~$4 |
| 階段 4 | 12 從 blind | ~$0.25 | ~$3 |
| 補答案重播 | 約 10 份 × 4 設定 × 2 | ~$0.03 | ~$2.5 |
| 驗證短呼叫、平手加跑 | | | ~$5 |
| **合計** | | | **約 $35（$30～45）** |

時間：完整一次約 3～5 分鐘，24 次完整 + 24 次從 blind，約 2.5～3 小時的呼叫，分 2～3 個 5 小時額度跑。

另外：最後選定的設定用完整流程新出一套（含錄音），Marsen 試聽。

### 5. 品質標準（照 Marsen 決定）

- V 規則一次過比例不降、AI 審稿結論不變差、盲答全對：定義和門檻見 §4
- 最後選定的設定新出一套（建議 S3：兩個以上的人、對話最長，最容易聽出問題），Marsen 試聽；試聽沒問題才把 `qgen.toml` 的定案設定留在分支上
- 結果、每一步選定的 model／effort 和理由寫進 `docs/308-*/reviews/acceptance-<日期>.md`，附每階段的 CSV

### 6. 分層與原則

- 設定集中在 `src/settings.py`（qgen.toml），fail-fast、不寫預設值（憲章 VI）
- 換 AI 執行者只動 `providers/text/claude_cli.py`；`split_prompt` 放 `core/prompt_kit.py`，手動模式只多一次「拿掉標記」（憲章 X：步驟合約不綁執行者）
- 結構化輸出是額外的保險，原本的 `extract_json` 路徑保留，`assemble` 的檢查不動（最終防線不變）
- 每個階段一個 commit，量測沒過就 revert 那個 commit（漸進式交付）

---

## 任務

- [ ] T1：每一步的 model／effort 設定
  - 影響：`src/settings.py`、`qgen.toml`、`tests/test_settings.py`
  - 驗證：`uv run pytest tests/test_settings.py`：沒設用全域；步驟覆寫 model、effort；全域 effort；錯的步驟名、錯的 effort 值、空字串 model 都報錯；只讀一次
  - 對應：AC-1
- [ ] T2：提供者每次呼叫帶這一步的 model／effort，用量記 `turns`、指紋鏈記 `effort`
  - 影響：`src/providers/text/claude_cli.py`、`src/core/usage.py`（CSV `turns` 欄）、`src/pipeline.py`／`src/core/meta.py`（stamp）、`src/steps/answer_fix/__init__.py`、`tests/fake_claude.py`（收 `--effort`、`--system-prompt-file`、`--json-schema`）、`tests/test_auto.py`、`tests/test_usage.py`
  - 驗證：測試確認 blind 帶 `--model claude-sonnet-5-5 --effort low`、plan 帶全域；指令列 `--model` 蓋過所有步驟；`claude_args`、CSV 看得到
  - 對應：AC-1
- [ ] T3：量測腳本，先驗證 `--effort` 有生效
  - 影響：`docs/308-*/reviews/measure.py`（不放 `src/`：只有這張用）
  - 驗證：拿一份真的盲答 prompt 用 `--effort low`、`high` 各跑 1 次，輸出 token（含思考）要明顯不同；對 #298 的 `usage-after.csv`、`events.jsonl` 跑腳本，數字和驗收紀錄一致
  - 對應：AC-4、AC-6
- [ ] T4：階段 0 基準量測（3 × 2）
  - 影響：`results/measure-308/`（不進版控）、驗收紀錄
  - 驗證：6 次都完成，腳本產出比較表
  - 對應：AC-6
- [ ] T5：最小系統提示（§2a）＋階段 1a 量測
  - 影響：`src/providers/text/claude_cli.py`、`tests/test_auto.py`、`tests/fake_claude.py`
  - 驗證：測試確認帶 `--system-prompt-file`、檔案內容是固定那段；量測表對照階段 0
  - 對應：AC-2
- [ ] T6：固定指示進系統提示（§2b）＋階段 1b 量測
  - 影響：先驗證斷點（2 次短呼叫）；`src/core/prompt_kit.py`（`split_prompt`）、14 個 `src/steps/*/prompt*.md`、`src/providers/text/claude_cli.py`、`src/providers/text/manual.py`、`src/steps/answer_fix/__init__.py`、`tests/test_prompt_source.py`、golden／snapshot 測試
  - 驗證：測試確認每個指示檔都有一個標記、標記前沒有 `{{`；兩套不同題組同一步的 fixed 完全相同；手動模式 prompt 沒有標記、內容 = fixed + data；量測表的快取讀取比例
  - 對應：AC-7（驗證不過：不改指示檔，只寫紀錄）
- [ ] T7：結構化輸出（§3）＋階段 2 量測
  - 影響：`src/steps/*/response*.schema.json`、`src/core/prompt_kit.py`（`step_schema_file`）、`src/providers/text/claude_cli.py`、`tests/test_auto.py`、新增 schema 測試
  - 驗證：每個有指示檔的步驟／section 都找得到 schema，schema 是合法 Draft 2020-12；`tests/fixtures` 裡現有的回覆都通過 schema；有 `structured_output` 用它、沒有退回 `extract_json`、都沒有存 `.failed.txt`；量測表的格式失敗、成本
  - 對應：AC-3
- [ ] T8：盲答、補答案降 effort（階段 3）
  - 影響：`qgen.toml`（量測時改）、`results/measure-308/`
  - 驗證：對照組＋ low 各 3 × 2；補答案重播；通過門檻見 §4
  - 對應：AC-4
- [ ] T9：盲答、補答案換模型（階段 4）
  - 影響：`qgen.toml`（量測時改）、`results/measure-308/`
  - 驗證：Sonnet、Haiku 各 3 × 2；補答案重播；通過門檻見 §4
  - 對應：AC-5
- [ ] T10：定案設定、Marsen 試聽、驗收紀錄
  - 影響：`qgen.toml`、`docs/308-*/reviews/acceptance-<日期>.md`、各階段 CSV
  - 驗證：每一步的 model／effort 和理由（含規劃、寫稿、AI 審稿維持 medium 的理由）都寫進紀錄；新出一套給 Marsen 試聽
  - 對應：AC-4、AC-5、AC-6
- [ ] T11：README、全部測試
  - 影響：`README.md`〈AI 設定（qgen.toml）〉〈AI 回覆：自動或手動〉〈看出題花了多少〉、`src/settings.py`／`claude_cli.py` 檔頭說明
  - 驗證：`uv run pytest -q`、`uv run ruff check .` 全過；README 有每一步設定的範例、effort 可用值、系統提示和結構化輸出的說明、`turns` 欄
  - 對應：AC-8

### 產出前對照

- 未被任務負責的 AC：無
- 對不到 AC 的任務：無
- 部分負責：AC-4「每一步試 effort」只試盲答、補答案（Marsen 決定），其餘三步在 T10 記「維持 medium」的理由

---

## 決定紀錄（團隊自行決定，Marsen 可推翻）

1. AC-7 和「換系統提示」拆成 1a、1b 兩個量測階段：1b 改了指示檔文字，和 1a 混在一起就分不出是哪一件影響品質
2. 階段 3、4 用凍結輸入只從 blind 跑：只換盲答／補答案時，重跑 plan、script 只會增加雜訊和花費
3. 補答案用重播 prompt 補樣本：自然觸發的次數不夠 3 × 2
4. 換模型時 effort 用階段 3 選定的值，不再各自掃 effort：一次只改一件；Sonnet 5.5 預設是 high，不帶 effort 等於同時改了兩件
5. 結構化輸出沒好處就 revert，不留開關（YAGNI）
6. 量測工具放 docs 資料夾，不放 `src/`

## 風險

- 每個設定 6 次樣本小，只能說「沒看到變差」，不能證明一樣（同 #298）
- 2b 改指示檔 → 所有舊題組顯示過期；也可能改變 AI 的表現（所以單獨量）
- 自訂系統提示後 Claude Code 不一定放快取斷點（T6 先驗證）
- `--effort` 打錯不報錯（設定檔自己檢查）；有沒有生效要 T3 驗證
- 結構化輸出每次多約 500 token 以上，格式錯又本來就少，很可能不划算
- Haiku 5.5 的 tokenizer 同樣的字多約 30% token；換模型後快取重新寫（跟著模型）
- 估計費用是牌價；訂閱額度怎麼算 cache 寫入不清楚，省多少額度不一定等於省多少錢
- 5 小時用量上限：一個階段跑到一半撞上就作廢重跑

## 待釐清

- [ ] 1. **快取時效（建議另開 PBI）**：Claude Code 把所有輸入寫成 1 小時快取（2 倍價），每套不同的內容幾乎讀不回來。#298 改後那套 S1 的 $0.84 裡，快取寫約 4.9 萬 token ≈ $0.39，是最大一筆。claude 執行檔裡有 `DISABLE_PROMPT_CACHING`、`ENABLE_PROMPT_CACHING_1H` 這類環境變數（沒驗證行為）。改成不快取或 5 分鐘可能比這張其他改動都省，但不在這張的 AC 裡。要不要另開一張？
- [ ] 2. 試聽那一套出哪個 section？建議 S3
- [ ] 3. 量測預估約 $35（牌價）、2～3 個 5 小時額度，可以嗎？
