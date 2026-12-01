# Design: 每一步各自設定模型和思考深度，照官方順序再省 token

**來源**：marsen/Marsen.Backlog#308（判級 `build`：不寫 spec，要寫 design）
**日期**：2026-11-26 初版；2026-12-01 改版兩次（Marsen 決定拆兩階段，之後再調整計畫）
**前面幾張**：#295（用量紀錄）、#298（`LEAN_ARGS`、`qgen.toml`）、#311（`prompt_cache = "5m"`、固定空資料夾、`--no-session-persistence`）

## 要解決的問題

量產 28 套考卷（#278）很花 token，真正卡住的是訂閱方案的 5 小時和每週額度。目標：**完成一套題組用的總 token 變少，品質不降**。

Marsen 2026-12-01 的決定（最後一版）：

1. **1a 換系統提示**：直接實作，只跑 1 套 S1 確認輸出沒變長、V 規則一次過、盲答全對，不做完整量測（約 8 萬 token，已同意）
2. **1b 結構化輸出、1c 指示順序：不做**（理由見 §3）
3. **寫稿（script）的 effort 不等 #309**，成為主要量測項目。品質看 V 規則一次過、盲答全對、Marsen 試聽；AI 審稿結論只記錄。**量測前停下給 Marsen 同意**
4. 先做（不花 token）：分析重寫、補答案的原因，提出能減少重寫的改法

---

## 1. 現在一套題組的 token 花在哪

資料（唯讀）：#311 定案設定（`5m`＋固定資料夾）之後的紀錄。S1 用 #311 驗收的 2 套 CSV 和 qg-309 的 2 次 `s1-car-0003`；S4 用 qg-314 的 14 套。**S2、S3 沒有 #311 之後的用量紀錄**。

牌價（從 `cost_usd` 反推）：一般輸入 $4、5 分鐘快取寫 $5、快取讀 $0.2、輸出 $20（每百萬）。

S1（每套約 76k token、$0.62、呼叫 8 次）：

| 步驟 | 呼叫 | 寫入（指示＋題組內容） | 快取讀（系統提示） | 輸出 | 占 token | 占費用 |
|---|---|---|---|---|---|---|
| plan | 1.0 | 2.5k | 3.1k | 1.7k | 10% | 8% |
| script | 2.0 | 11.5k | 4.9k | 12.0k | 37% | **48%** |
| blind | 1.5 | 3.9k | 3.6k | 0.6k | 11% | 5% |
| ai_review | 2.0 | 10.6k | 4.9k | 7.6k | 30% | **34%** |
| answer_fix | 1.5 | 5.1k | 3.6k | 0.3k | 12% | 5% |
| **合計** | **8** | **33.6k（44%）** | **20.1k（27%）** | **22.2k（29%）** | | **$0.62** |

S4（每套約 49k token、$0.43、呼叫 5.4 次）：script 占費用 65%、ai_review 21%。

| 部分 | 占 token | 占費用 | 說明 |
|---|---|---|---|
| Claude Code 系統提示 | 24～27% | <1% | 每次呼叫讀快取 2,427 token，另約 600 token 每次重寫（Claude Code 自己加的，換不掉） |
| 輸入（指示檔＋題組內容） | 43～44% | 26～27% | 題組內容每套不同，讀不回來 |
| 輸出 | 29～33% | **72～75%** | 思考約占一半到七成（script、ai_review、plan；盲答幾乎不思考） |
| 重寫、補答案（以上三塊的一部分） | S1 46～51%、S4 27% | S1 36～43%、S4 21% | 見 §2 |

**結論**：大頭是 script 的輸出（思考），所以 script effort 是主要量測項目；其次是重寫、補答案。

---

## 2. 重寫、補答案的原因（唯讀分析，沒花 token）

資料：`~/Repo/Marsen/Question.Generator/results/` 與各 worktree 的 `events.jsonl`（同一事件在多份複本只算一次）、被擋下的稿子（`responses/script.*.bak.json`）、AI 審稿回覆（`responses/ai_review*.json`）。11/24 之後的 28 次執行逐一看過呼叫順序；token 用 #295 之後有用量的 101 次呼叫平均。

### 每一次重做花多少

| 重做 | 內容 | 每次 token | 每次牌價 |
|---|---|---|---|
| V 規則擋下 → 重寫稿子 | script 1 次（輸入是指示＋上一版稿子＋問題清單，輸出約 3k） | **約 12～13k** | 約 $0.10 |
| AI 審稿擋下 → 只補答案 | answer_fix＋再審一次 | 約 17k | 約 $0.09 |
| AI 審稿擋下 → 重寫稿子 | answer_fix（判斷問題在哪）＋script＋blind＋ai_review | **約 35k** | 約 $0.23 |

### 誰擋下、幾次

**V 規則**（重寫稿子）：

| Section | 執行次數 | 擋下／每次 | 規則 |
|---|---|---|---|
| S1（含舊紀錄 168 次） | | 0.31 | V11 17、V7 14、V3b 9、V15 6、V9 5、其他 7 |
| S2 | 5 | **1.4** | 全是 V11 |
| S3 | 4 | 0.5 | V1、V11 |
| S4 | 18 | 0.5 | 全是 V11 |

**V11（答案之間至少隔 25 個字）是最大宗**。重新量 10 份被擋下的稿子：7 份只差 1～4 個字（22、24、24、24、21、22、22），只有 2 份差很多（7～12）。原因：間距是從上一題「證據句」的結尾量到下一題證據句的開頭，證據句是一整句（平均 20～26 個字），AI 自己估字數很容易差一點點。

**AI 審稿**（補答案或重寫稿子）：

| Section | 擋下／每次 | 原因 |
|---|---|---|
| S1 | 約 1 | 可接受答案加了冠詞超過字數（「the ___ Hotel」，#298、#311 各次都出現）；稿子裡別的名詞也填得進空格（「top level」對 comprehensive、「travel show」對 podcast）；單複數都說得通 |
| S4 | 0.27 | 全是 `ambiguity`：同一輪講到的另一個名詞也填得進空格（`structure`、`guidelines`、`bees`、`produce`） |

S1 的指示檔只有「兩個字的答案，最後一個字不能單獨講」（規則 8），沒有 S4 規則 10 那條「別在答案旁邊講另一個也填得進空格的名詞」。

### 能減少重做的改法（都不在這張，另開 #321）

| 改法 | 怎麼做 | 預估省多少 | 誰決定 |
|---|---|---|---|
| A. V11 留餘裕 | script 指示檔寫「至少 35 個字」（程式照樣檢查 25） | S2 每套約 12k、S4 約 6k（10～15%） | 團隊可做（只改指示） |
| B. V11 改量答案之間 | 間距改從答案字量，不從整句證據量 | 同上，而且幾乎不會再擋 | **Marsen**（改規則意思） |
| C. S1 指示加「別講另一個也填得進空格的名詞」 | 把 S4 規則 10 的寫法搬到 S1 `prompt.md` | S1 每套最多約 35k（審稿重寫鏈） | 團隊可做 |
| D. 可接受答案不超過字數 | 程式產生加冠詞的可接受答案時檢查字數 | S1 每套約 17k（補答案鏈） | 已在 #309 範圍 |

A、C 改了指示檔，`prompt_hash` 會變（舊題組顯示過期），也要量品質，所以不放進這張。

---

## 3. 第一階段：1a 換系統提示（AC-2）

做法（`providers/text/claude_cli.py`）：每次呼叫加 `--system-prompt`，內容是固定一段（常數 `SYSTEM_PROMPT`）：

```
You are one step of a program that writes IELTS-style listening practice material. The user message contains the whole task. Follow it exactly. Reply with exactly one JSON object as the task specifies: no code fences, no commentary.
```

**保留什麼**：Claude Code 原本的系統提示都是寫程式、用工具、環境、工作目錄、記憶路徑的說明，出題用不到（#298 已關掉工具和設定）。只留「照 user 訊息做」「只回一個 JSON」。出題規則本來就全在指示檔（user 訊息），不搬。`claude_args` 會記下整段文字，改了文字看得出來。

預期：每次呼叫少讀約 2,400 token 快取。S1 每套 8 次 → **少約 19k token（−25%）**；照價錢算 <1%。要看輸出（思考）有沒有變長。

**驗證**：跑 1 套 S1（`s1-car-0003`），看輸出 token、V 規則一次過、盲答全對；AI 審稿結論只記錄。結果（`reviews/acceptance-20261201.md`）：換系統提示本身約 −24%（每次輸入少約 2.3k）；這套總 token 75.8k → 51.2k（−32%），其中約 8 點是輸出變短，只有 1 套不算證據。盲答全對，V11 擋 1 次（以前就有）。快取讀變 0（2,427 那段消失，寫入只多約 100），影響很小。

**指紋**：系統提示不算進 `prompt_hash`（只算步驟指示檔），換掉後現有題組不會顯示過期。和 `--model` 一樣屬於「怎麼呼叫 AI」，要追溯看 `events.jsonl` 的 `claude_args`。

### 不做的兩項

- **1b 結構化輸出（`--json-schema`）**：格式錯誤本來就幾乎沒有（qg-accept 69 次 0 次；qg-314 76 次 1 次），pipeline 也沒有格式錯自動重試。每次呼叫反而多約 520 token（工具定義）。沒東西可省
- **1c 固定指示進系統提示**：token 數不變，只是寫快取變讀快取，照價錢算省 3～8%；改指示檔會讓所有舊題組顯示過期；完整量測約 50 萬 token，和量產好幾份考卷才省得回來的量差不多

AC-3、AC-7 以「評估過、不做」結案，理由寫進驗收紀錄。

---

## 4. 主要量測：script 的 effort（AC-1、AC-4）

### 先做（不花 token）

AC-1：`qgen.toml` 每一步設定 `model`、`effort`：

```toml
[ai]
model = "opus"
prompt_cache = "5m"

[ai.steps.script]
effort = "low"
```

- 步驟名：`plan`、`script`、`blind`、`ai_review`、`answer_fix`、`choice_fix`；寫錯 → `ConfigError`
- `effort` 只收 `low`／`medium`／`high`／`xhigh`／`max`（claude 收到不認得的值只警告、照預設跑，所以要自己擋）
- 沒寫 `effort` 就不帶 `--effort`（用模型預設，Opus 5.5 是 medium）；指令列 `--model` 仍優先
- 用量紀錄的 `claude_args` 看得到每一步帶了什麼

### 量測（script effort 和換模型共用同一批執行）

**script effort**

- **只改 script 的 effort：medium（預設）→ low**。目的是省，所以不往上試
- 對照組 M：1a 設定（script medium），3 套（S1 `s1-car-0003`、S2 `s2-volunteer-0003`、S3 `s3-study-0002`）× 2 次。1a 驗證跑的那套 S1 算第 1 次，再跑 5 次
- 實驗組 L：`[ai.steps.script] effort = "low"`，同樣 3 套 × 2 次
- 不另外花 token 驗證 effort 有效：L 第一套的第一次 script 呼叫跑完就看輸出 token（medium 約 6～10k），沒有明顯變少就停下查
- 跑法：從 qg-accept 複製到 `results/measure-308/<組>/<id>-<第幾次>/`（不含錄音），`run <題組> --from plan --until ai_review --force --text claude`
- 比較：每套總 token（含重寫、補答案）、script 輸出 token、V 規則一次過、盲答全對（沒有 B1）、每一步格式錯誤次數（S2、S3 順便補上 1a review 建議 6：plan／script 的 s2、s3 指示檔和 choice_fix 換系統提示後有沒有格式錯）；AI 審稿結論只記錄
- **採用門檻**：V 規則一次過次數 ≥ 對照、盲答全對次數 ≥ 對照、每套平均總 token 比對照低；只差 1 次時三套各加跑 1 次再比
- 注意：low 想得少，可能讓 V 規則擋更多、重寫更多。重寫一次約 12～13k token，所以看的是含重寫的總 token
- **Marsen 試聽**：L 組通過後，拿 L 組 S3 第 1 次加錄音（錄音不用 Claude 額度），Marsen 試聽沒問題才把 `effort = "low"` 留在 `qgen.toml`

**換模型：盲答、補答案（AC-5，Marsen 12/01：要量）**

試 `claude-sonnet-5-5`、`claude-haiku-5-5`，各用模型自己的預設 effort（不帶 `--effort`）。不重跑 plan、script，拿 M、L 兩組跑出來的題組當凍結輸入：

- **盲答**：M、L 共 11 套，每套複製一份，`run <複本> --from blind --until compare --force --text claude --model <模型>`（只跑 blind 和比對）。品質：**盲答全對**，逐題比：Opus 在同一份稿子答對的題，換的模型也要答對（沒有新的 B1）。11 套 × 2 個模型 = 22 次呼叫
- **補答案**：只有 AI 審稿擋下才會跑（S2、S3 是選擇題，走 choice_fix，不跑 answer_fix），自然次數不夠。重播：收集 11/26 之後存下的 `prompts/answer_fix.md` 和 Opus 的回覆 `responses/answer_fix.json`（現有約 6 份＋這次量測產生的 S1 約 3 份），用同一份 prompt 給每個模型各跑 2 次（`measure.py` 呼叫 claude 提供者，`kind = answer_fix`、指定模型，寫到暫存資料夾）
  - 品質一：判斷（`fix_in`：答案清單／對話）和 Opus 一樣
  - 品質二：**補上的答案被 AI 審稿接受的比例**。回覆和 Opus 一樣（同 `fix_in`、補的答案經 `_allowed` 過濾後一樣）就沿用 Opus 那次的審稿結果；不一樣的，複製題組、套上這個模型的補答案，重跑一次 AI 審稿（Opus）看是否接受，最多 6 次
- **採用門檻**：盲答沒有新的 B1；補答案判斷全部和 Opus 一樣，被接受的比例 ≥ Opus；而且每次呼叫的 token 比 Opus 少。兩個模型都過就選 token 少的
- **對整套的影響**：盲答、補答案合計只占費用約 10%，整套最多省約 8%；Haiku 同樣的字多約 30% token，要看實際數字

### 預估用量

| 項目 | 次數 | token | 牌價 |
|---|---|---|---|
| M 組（medium） | 5 套（1a 那套算 1 次） | ~0.40M（每套 75～90k） | ~$3.3 |
| L 組（low） | 6 套 | ~0.40～0.50M（每套 65～85k） | ~$3.5 |
| 盲答換模型 | 22 次呼叫 | ~0.09M（每次約 3～5k） | ~$0.3 |
| 補答案重播 | 約 9 份 × 2 模型 × 2 次 = 36 次 | ~0.15M（每次約 4k） | ~$0.3 |
| 補答案不一樣時重跑審稿 | 最多 6 次 | ~0.07M | ~$0.4 |
| **合計** | | **約 1.1～1.2M** | **約 $8** |
| 平手加跑（最多一組 3 套） | | +0.25M（合計 1.4M） | +$2 |

沒超過 Marsen 定的 1.5M。實際用量超過 1.5M 就停下回報。

**額度安排**：官方沒公開 5 小時額度是多少 token；11/30 一個小時內出題用了 61 萬 token 沒撞到上限。照 Marsen「每個額度最多用一半」，保守抓每個 5 小時額度最多約 **0.35M（約 4 套完整文字步驟）**，跑完就停下等下一個額度；中途看到撞上限（呼叫 1～2 秒就失敗、0 token）也停下。全部約要 4 個額度。

順序（讓前面的結果早點看出要不要繼續）：

1. 額度 1：M S2#1 → M S3#1 → L S1#1 → L S2#1
2. 額度 2：L S3#1 → M S1#2 → M S2#2 → M S3#2
3. 額度 3：L S1#2 → L S2#2 → L S3#2，加盲答換模型（22 次，約 0.09M）
4. 額度 4：補答案重播、需要時重跑審稿、平手加跑

每次跑前確認沒有其他出題在跑（`ps` 看不到 `src run`、`claude -p`），一次只跑一套。

### 如果 low 通過，每套省多少

script 輸出每套約 12k（S1、S4），其中思考一半以上。假設思考減半 → 每套少約 3～4k 輸出 token（token 數 −5%），照價錢算 −10～15%（輸出單價高）。實際以量測為準。

---

## 5. 不在這張

- 減少重寫、補答案（§2 的 A～C 在 #321；D 在 #309）
- 結構化輸出、指示順序（§3，評估過不做）
- 批次處理（訂閱方案不能用）、多模型協作、快取時效（#311 已定）
- plan、ai_review 的 effort（script 結果出來再決定要不要開）

## Marsen 要決定的點

（已決定，12/01）script effort 量測同意；換模型要量；減少重寫另開 #321。目前沒有待決定的點。

## 任務

- [x] T1：1a 換系統提示。`claude_cli.py`（`SYSTEM_PROMPT`、`SYSTEM_ARGS`）、`tests/fake_claude.py`、`tests/test_auto.py`、`tests/test_usage.py`。對應 AC-2
- [x] T2：1a 跑 1 套 S1，結果寫進驗收紀錄（`reviews/acceptance-20261201.md`：換系統提示本身約 −24%，品質沒看到變差）。對應 AC-2、AC-6
- [x] T3：每一步 model／effort 設定（`settings.py`、`claude_cli.py`、`answer_fix`／`choice_fix` 呼叫處、`qgen.toml`、`tests/test_settings.py`、`tests/test_auto.py`）。對應 AC-1
- [x] T4：量測腳本 `docs/308-*/reviews/measure.py`（從 `events.jsonl`、`check.json` 算 §4 的欄位；補答案重播 `replay_answer_fix.py`、盲答比較 `measure_blind.py`）
- [x] T5：script effort 量測（M、L 組）。low 沒通過（V 一次過 1/6 對 3/6），維持 medium，所以不試聽（§4：L 組通過後才試聽）。對應 AC-4、AC-6
- [x] T5b：盲答、補答案換模型（共用 M、L 組的題組）。盲答改 Sonnet 5.5（Marsen 12/01），補答案維持 Opus。對應 AC-5
- [x] T6：驗收紀錄（含 AC-3、AC-7 不做的理由）；README〈AI 設定（qgen.toml）〉〈AI 回覆：自動或手動〉；`uv run pytest -q`、`uv run ruff check .` 全過。對應 AC-8

## 決定紀錄（團隊自行決定，Marsen 可推翻）

1. 系統提示用 `--system-prompt` 直接帶文字（不用檔案）：只有一小段，`claude_args` 記下整段，改了看得出來
2. script effort 只試 low，不往上試：目的是省
3. 試聽用實驗組跑出來的那套加錄音，不另外出一套：不多花文字步驟的額度
4. 重寫原因的改法（§2）不放這張：改指示檔要另外量品質，混在 effort 量測裡會分不出是哪一件的影響
5. 換模型用 M、L 組的題組當凍結輸入，不另外跑完整流程：只換盲答、補答案時重跑 plan、script 只會加雜訊和花費
6. 補答案用重播 prompt 補樣本：自然觸發次數不夠，而且 S2、S3 不會觸發
7. 每個 5 小時額度最多約 0.35M：額度大小不知道，照 Marsen「最多用一半」保守抓
8. 盲答採用門檻改看價錢（Marsen 12/01）：§4 原寫「每次呼叫的 token 比 Opus 少」，Sonnet 實際 +1%。改看正確率相同（11／11）、牌價 −49%，官方用量說明建議多數工作用 Sonnet（token 成本比 Opus 低），所以採用 Sonnet 5.5
