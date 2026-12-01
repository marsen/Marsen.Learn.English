# 驗收紀錄：#308 script effort、盲答／補答案換模型

**對象**：branch `feat/308-effort`
**環境**：Claude Code 2.1.333，`claude-opus-5-5`，`prompt_cache = "5m"`，1a 系統提示，訂閱方案
**計畫**：design §4。M 組＝script medium（預設，不帶 `--effort`）；L 組＝`[ai.steps.script] effort = "low"`

## 進度

| 額度 | 跑了什麼 | token |
|---|---|---|
| 1（12/01 04:05～04:37Z） | M S1#1（1a 驗證那套）、M S2#1、M S3#1、L S1#1、L S2#1、L S3#1、M S1#2 | 約 0.29M |
| 2（12/01 09:02～09:13Z） | M S2#2、M S3#2、L S1#2、L S2#2、L S3#2 | 約 0.22M |
| 3（12/01 12:53～13:00Z） | 盲答換模型 22 次、補答案重播 32 次 | 約 0.2M |

量測合計約 0.76M（含 1a 那套），沒超過 Marsen 定的 1.5M。

每個額度最多約 0.35M（Marsen：最多用一半）。每次跑前用 `ps` 確認沒有其他 `src run`、`claude -p` 在跑，一次只跑一套。L 組跑的時候 `qgen.toml` 暫時加上 `[ai.steps.script] effort = "low"`，跑完還原（沒有 commit）。

M、L 兩組各 3 套 × 2 次跑完。額度 3（12/01 12:53～13:00Z）：盲答換模型 22 次＋補答案重播 32 次，約 0.2M。

## script effort：M（medium）對 L（low）

明細：[measure-effort.csv](measure-effort.csv)（`measure.py` 產生，只算 04:00Z 之後的事件）

| 組 | 題組 | 呼叫 | 總 token | script 輸出 | V 一次過 | 重寫／停下 | B1 | 格式錯 | AI 審稿（只記錄） |
|---|---|---|---|---|---|---|---|---|---|
| M | S1#1 | 8 | 51,202 | 9,030 | 否（V11） | V 重寫 1 | 0 | 0 | 停下 |
| M | S1#2 | 8 | 51,123 | 9,834 | 否（V9） | V 重寫 1 | 0 | 0 | 停下 |
| M | S2#1 | 5 | 42,690 | 10,481 | 否（V11） | V 重寫 1 | 0 | 0 | 過 |
| M | S2#2 | 9 | 72,864 | 15,784 | 是 | 審稿後重寫 1、V 重寫 1 | 0 | 0 | 重做後過 |
| M | S3#1 | 4 | 34,298 | 8,944 | 是 | 無 | 0 | 0 | 過 |
| M | S3#2 | 4 | 31,645 | 7,662 | 是 | 無 | 0 | 0 | 過 |
| L | S1#1 | 5 | 34,499 | 7,624 | 否（V9） | V 重寫 1 | 0 | 0 | 過 |
| L | S1#2 | 4 | 32,062 | 7,946 | 否（V11、V26） | **V 重寫 2 次還是沒過，停下** | 沒跑到 | 0 | 沒跑到 |
| L | S2#1 | 5 | 39,470 | 7,421 | 否（V11） | V 重寫 1 | 0 | 0 | 過 |
| L | S2#2 | 6 | 49,452 | 8,053 | 否（V11） | V 重寫 2 | 0 | 0 | 過 |
| L | S3#1 | 5 | 38,937 | 5,680 | 否（V11） | V 重寫 1 | 0 | 0 | 過 |
| L | S3#2 | 4 | 30,576 | 5,223 | 是 | 無 | 0 | 0 | 過 |

| | M（6 套） | L（6 套） | 差 |
|---|---|---|---|
| 每套平均總 token | 47,304 | 37,499 | −21% |
| 每套平均 script 輸出 | 10,289 | 6,991 | −32% |
| 每套平均牌價 | $0.488 | $0.371 | −24% |
| V 規則一次過 | **3／6** | **1／6** | 少 2 次 |
| 驗證沒過停下 | 0 | **1**（S1#2） | |
| 盲答全對（跑到的） | 6／6 | 5／5 | |
| 格式錯誤 | 0 | 0 | |

- L S1#2：低 effort 寫的稿子，證件號碼 64170258 前後兩輪拿「17／70」說事，沒寫 `read_as`（V26，#310），重寫 2 次都沒補好，停在驗證，沒有跑盲答和審稿。這套的 token 少是因為沒跑完，不是省
- M 組的平均被 S2#2 拉高（審稿擋下後重寫對話，72.9k）；不算這套，M 平均 42.2k，L 跑完的 5 套平均 38.6k（−9%）
- **對照 design §4 的採用門檻：V 規則一次過 L 1 次 < M 3 次，差 2 次（不是只差 1 次，不加跑）→ 不採用 script `effort = "low"`**。省下的 token 主要來自思考變少，但換來更多 V 規則重寫，還有一套過不了驗證
- 1a review 建議 6：S2、S3 共 8 套（plan、script、blind、ai_review 的 s2／s3 指示檔）格式錯誤 0；choice_fix 觸發 1 次（M S2#2），格式正常

## 盲答換模型

做法：M、L 組跑完盲答的 11 套（L S1#2 沒跑到盲答，不算），每套複製一份，`run <複本> --from blind --until compare --force --text claude --model <模型>`，稿子和 Opus 那次一樣。不帶 `--effort`（用模型預設）。明細：[measure-blind.csv](measure-blind.csv)（`measure_blind.py` 產生）。

| 模型 | 次數 | 每次 token | 輸出 | 每次牌價 | B1（答錯） | B2 |
|---|---|---|---|---|---|---|
| Opus 5.5（原本） | 11 | 3,154 | 340 | $0.0209 | 0 | 3 |
| Sonnet 5.5 | 11 | 3,178（+1%） | 360 | $0.0106（−49%） | **0** | 3 |
| Haiku 5.5 | 11 | 3,633（+15%） | 793 | $0.0008（−96%） | **1**（M S3#2 q03：選了陷阱選項 B，答案是 C） | 1 |

- Sonnet：11 套全對，B2 也和 Opus 差不多（M S1#1 報 q06、q10，Opus 報 q06、q07）。token 數幾乎一樣，只有價錢減半
- Haiku：掉進一題 distractor 陷阱（Opus、Sonnet 都答對），不符合「沒有新的 B1」；而且想得比較多、tokenizer 不同，token 數反而 +15%
- **選 Sonnet 5.5**。對整套的影響：盲答每套 1～1.5 次，token 數不變，牌價每套約少 $0.01～0.015（約 −2～3%）

## 補答案換模型

做法：8 份存下的補答案 prompt（`prompts/answer_fix.md`）和 Opus 當時的回覆，每個模型各重播 2 次（`replay_answer_fix.py`，在暫存資料夾呼叫，不動題組）。明細：[replay-answer-fix.csv](replay-answer-fix.csv)。

| 模型 | 次數 | 每次 token | 每次牌價 | 判斷和 Opus 一樣（答案清單／對話） |
|---|---|---|---|---|
| Opus 5.5（原本，1a 之後） | — | 約 3,500 | 約 $0.018 | — |
| Sonnet 5.5 | 16 | 3,687（+5%） | $0.0062 | 12／16 |
| Haiku 5.5 | 16 | 3,946（+13%） | $0.0004 | 12／16 |

不一樣的地方：

- **s4-bee-0001**（「harvest」單數也該算對）：Opus 判答案清單、補上 harvest。Sonnet 2 次都判成對話問題 → 自動流程會去重寫對話（約 35k token），反而更貴。Haiku 1 次和 Opus 一樣，1 次題號回錯
- **s1-car-0002**（可接受答案「the Fernley Hotel」超過字數）：Opus 判答案清單但沒補東西；Sonnet 2 次、Haiku 1 次判對話。這題本來就該由程式拿掉超過字數的寫法（#309），哪邊都不算對
- **qg-309 s1-car-0003**（「top level」也填得進保險那格）：Opus 判對話；**Haiku 2 次都把「top level」補成可接受答案**。top level 是對話裡另一個選項的說法，不是同一個答案，補了會讓錯的答案得分。程式的 `_allowed` 擋不住（字在對話裡、沒超過字數、不是陷阱答案）

沒有重跑 AI 審稿看「補的答案被接受的比例」：Sonnet 不一樣的都是判成對話（沒補答案，沒東西可審）；Haiku 補的 top level 不用審就知道是錯的。省下約 6 次審稿的 token。

**兩個都不採用，補答案維持 Opus**：判斷和 Opus 不一樣的比例都是 1/4；Sonnet 的錯會多觸發一次重寫對話（約 35k），Haiku 會補進錯的答案。token 數兩個都比 Opus 多。

## 結論：每一步的設定

| 步驟 | 模型 | effort | 理由 |
|---|---|---|---|
| plan | Opus 5.5 | 預設（medium） | Marsen 決定不動 |
| script | Opus 5.5 | 預設（medium） | low 的 V 規則一次過 1/6 對 3/6，還有一套過不了驗證（上面） |
| blind | **Sonnet 5.5** | 預設 | 11 套全對，token 數一樣、價錢減半；Haiku 答錯 1 題 |
| ai_review | Opus 5.5 | 預設（medium） | Marsen 決定不動（品質關卡） |
| answer_fix | Opus 5.5 | 預設（medium） | Sonnet、Haiku 判斷都有 1/4 和 Opus 不一樣，代價比省的多 |
| choice_fix | Opus 5.5 | 預設（medium） | 沒量（這次只觸發 1 次） |

## 決定（Marsen 2026-12-01）

**盲答換成 Sonnet 5.5**，其他步驟維持 Opus 5.5、預設 effort。`qgen.toml`：

```toml
[ai.steps.blind]
model = "claude-sonnet-5-5"
```

依據：

- 正確率相同：11 套盲答 Sonnet 全對（11／11），和 Opus 一樣；B2 警示也差不多
- 牌價 −49%（每次 $0.0209 → $0.0106）；token 數幾乎一樣（+1%）
- 官方用量說明建議多數工作用 Sonnet，因為 token 成本比 Opus 低（[Manage usage credits for paid Claude plans](https://support.claude.com/en/articles/12429409-manage-usage-credits-for-paid-claude-plans)）
- 訂閱額度裡各模型怎麼折算（倍率）官方沒公開，所以省多少額度量不出來；如果額度只看 token 數，這一項幾乎沒效果。這張真正省 token 的是 1a 換系統提示（約 −24%）

驗證：`doctor` 顯示「每一步：blind claude-sonnet-5-5」；`uv run pytest -q` 1065 passed；`uv run ruff check .` All checks passed。改了模型不會讓現有題組顯示過期（指紋不含模型，和 1a 系統提示一樣，用 `events.jsonl` 的 `claude_args`、`usage.model` 追溯）。

## 驗收條件逐條對照

| AC | 結果 | 證據 |
|---|---|---|
| AC-1 每一步設定 model、effort，沒設用 `[ai]`，啟動讀一次 | ✅ | `src/settings.py`（`step_settings`、寫錯就報錯）、`claude_cli.py`（每次帶這一步的 `--model`／`--effort`）；`tests/test_settings.py`、`tests/test_auto.py` |
| AC-2 換掉系統提示，量省多少、品質 | ✅ | 1a 已合併（PR #31）；`acceptance-20261201.md`：約 −24%，品質沒看到變差；S2、S3 共 8 套格式錯誤 0（上面） |
| AC-3 結構化輸出 | 評估過、不做 | 格式錯誤本來就幾乎沒有（qg-accept 69 次 0 次、qg-314 76 次 1 次，這次 12 套 0 次），每次呼叫反而多約 520 token。design §3，Marsen 12/01 同意 |
| AC-4 每一步試 effort，記下選定值和理由 | ✅ | script 試了 low，不採用（上面）；plan、ai_review 維持預設是 Marsen 決定；blind、answer_fix、choice_fix 用模型預設 |
| AC-5 換模型只試盲答、補答案 | ✅ | 盲答改 Sonnet 5.5、補答案維持 Opus（上面）；寫稿、審稿沒換 |
| AC-6 每個改動量總成本和品質訊號，一次改一件 | ✅ | `measure-effort.csv`、`measure-blind.csv`、`replay-answer-fix.csv`；AI 審稿結論照 Marsen 12/01 只記錄 |
| AC-7 固定指示在前讓快取吃得到 | 評估過、不做 | 快取只比對到斷點，要搬進系統提示才有用；token 數不變、只省 3～8% 價錢，又會讓所有舊題組顯示過期，量測花費和省下的差不多。design §3，Marsen 12/01 同意 |
| AC-8 原有測試全過、README 說明每一步設定 | ✅ | `uv run pytest -q`、`uv run ruff check .` 全過；README〈AI 設定（qgen.toml）〉 |
