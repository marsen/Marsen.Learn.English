# 驗收紀錄：#321 減少重寫（A＋C）

**對象**：branch `feat/321-fewer-rewrites`
**環境**：Claude Code，`claude-opus-5-5`（盲答 `claude-sonnet-5-5`），`prompt_cache = "5m"`，1a 系統提示，script effort 預設（medium），訂閱方案
**改了什麼**：A 寫稿指示間距寫 35（V11 照樣檢查 25）；C S1 規則 8 補「答案前後兩輪別講另一個也填得進那一列的名詞」。見 [design](../designs/design.md)

## 怎麼量

- 改之前：#308 M 組 6 套（`docs/308-*/reviews/measure-effort.csv`），沒重跑
- 改之後：同樣 3 套 × 2 次，從 qg-accept 複製到 `results/measure-321/<id>-<n>/`（不含錄音），`run <題組> --from plan --until ai_review --force --text claude`
- 2026-12-01 14:22～14:39Z，一次只跑一套，每套跑前 `ps` 確認沒有其他 `python -m src run`、`claude -p`；不錄音、不跑 listen
- 明細：[measure-after.csv](measure-after.csv)（#308 的 `measure.py`，`--since 2026-12-01T14:00Z`）、[review-gate-after.csv](review-gate-after.csv)（`measure_review.py`，每次審稿會擋打包的項目。第一版用備份檔名的時間篩，把複本帶來的舊審稿也算進去；那 6 份都沒有擋下項目，結論不受影響。已改成照 `events.jsonl` 的審稿次數取最後幾份，重跑結果一樣）
- **實際花費 238,995 token**（上限 0.35M；`measure-after.csv` 加總。第一版寫 238,987 是跑的途中估的，review 更正）
- 修正後重跑 S1 兩套（見〈修正：專有名詞欄位要拼字〉）另花 101,278 token

## 每套結果

| 題組 | 呼叫 | 總 token | script 輸出 | V 一次過 | V 擋下 | B1 | 格式錯 | AI 審稿 |
|---|---|---|---|---|---|---|---|---|
| S1#1 | 4 | 31,089 | 11,646 | 是 | — | 0 | 0 | 過（沒擋） |
| S1#2 | 5 | 41,311 | 13,015 | 否 | V26、V9（重寫 1 次過） | 0 | 0 | 過（沒擋） |
| S2#1 | 4 | 30,937 | 7,100 | 是 | — | 0 | 0 | 過 |
| S2#2 | 4 | 35,219 | 10,475 | 是 | — | 0 | 0 | 過 |
| S3#1 | 8 | 63,757 | 13,845 | 是 | — | 0 | 0 | 重做後過（consistency：問卷「整學期開放」和「考試期間才發」對不上，重寫 1 次） |
| S3#2 | 4 | 36,682 | 11,344 | 是 | — | 0 | 0 | 過 |

## 前後比較

| | 改之前（#308 M，6 套） | 改之後（6 套） | 差 |
|---|---|---|---|
| **V11 擋下次數** | **3**（S1#1、S2#1、S2#2） | **0** | −3 |
| V 規則一次過 | 3／6 | 5／6 | +2 |
| 其他 V 規則擋下 | V9 ×1 | V26、V9 ×1（同一次） | 持平（V26 是 #310 的號碼念法，和這張無關） |
| **S1 審稿擋下：旁邊名詞也填得進** | **2**（q10 travel show、q06 automatic） | **0** | −2 |
| S1 審稿擋下（全部） | 4 次（另 2 次是可接受答案：comprehensive insurance、small hatchback） | 0 | −4 |
| S1 最後結論 | 2 套都停下（不能打包） | 2 套都沒擋（可以打包，`needs_human`，見下） | 變好 |
| 盲答全對 | 6／6 | 6／6 | 持平 |
| 格式錯誤 | 0 | 0 | |
| 審稿後重寫 | 1（S2#2） | 1（S3#1，consistency） | 持平 |
| **每套平均總 token** | **47,304** | **39,833** | **−16%** |
| 每套平均 script 輸出 | 10,289 | 11,238 | +9% |
| 每套平均牌價 | $0.488 | $0.433 | −11%（盲答換 Sonnet 約占 $0.01） |

- 總 token 少的主要原因是重做少：改之前 S1 兩套各 8 次呼叫（V 重寫＋審稿重寫＋補答案），改之後 4～5 次
- script 第一份稿子輸出多約 9%：間距要求變大，稿子也長一點（S1 約 675 → 745 字，還在目標 650～800 內，沒有 V11 長度警示）
- 盲答模型不同（改之前 Opus、改之後 Sonnet）：#308 量過 token 數幾乎一樣（+1%），所以總 token 可以比；牌價差裡約 $0.01／套是盲答換模型
- 每組只有 2 套，這是「看到」的訊號，不是統計證據

## 品質訊號（AC-3）

- **S1 住宿名稱沒拼字母（回退，已修）**：改之後 S1 兩套的 q05（Harcourt Lodge、Barton Lodge）都沒拼出字母，AI 審稿各報 1 條 `other` warn（不擋打包，結論變 `needs_human`）
  - 獨立 review（`review-20261201-01.md`）查了基準：舊指示下 car-rental 的 `hotel_name` 8 份稿子有 7 份 AI 自己拼了；新指示 3 份稿子（含 V 重寫前那份）0 份拼。**很可能是新規則 8 引起的**：它讓 AI 對答案旁邊多說的東西變保守，照每列的「what to do」字面做（`word` 型是「state it directly once」），自發的拼字就沒了。第一版寫「看稿子沒看出和新規則有關」低估了
  - 根本原因是主題把專有名詞標成 `word`：指示不要求拼、V8 也不檢查，以前是 AI 自發拼字才遮住
- S3#1 consistency 擋下：問卷的時間前後矛盾，和間距、名詞規則無關（S3 指示檔沒改，只有間距數字變了）；改之前 S2#2 也有 1 次審稿重寫
- S1#2 的 q06 naturalness warn（客人回應店員沒提過的 hatchback）：對話接話問題，不擋打包

## 修正：專有名詞欄位要拼字（Marsen 12/01 決定同一張修）

做法：主題裡要聽拼字才寫得出的專有名詞欄位，從 `word` 改成會被要求拼字的類型（不放寬 V 規則，也不另外改指示）。改了以後寫稿指示的「what to do」會要求拼字，V8 也會擋沒拼的稿子。

| 主題 | 欄位 | 表格上 | 改成 | 依據 |
|---|---|---|---|---|
| car-rental | `hotel_name` | Staying at ___ | `name_spelled` | 歷來答案 Fernley Lodge、Kestrel Lodge、Harcourt Lodge…；和 `cottage`（有名字的住處）同類 |
| car-rental | `company_name` | Visiting the offices of ___ | `name_spelled` | 公司名稱 |
| clinic-registration | `employer` | Works for ___ | `name_spelled` | 歷來答案 Oakfield |
| gym-membership | `employer` | Works for ___ in the city centre | `name_spelled` | 同上（雇主）。以前出過 a publisher、architects，改了以後只會出公司名 |
| job-agency | `current_employer` | Currently works for ___ | `name_spelled` | 同上 |
| library-card | `branch` | Prefers the ___ branch | `place` | 歷來答案 Eastgate、Hillcrest（地名） |
| gym-membership | `campus` | Studies at the ___ campus | `place` | 校區名（地名） |

- 陷阱跟著改成 `spelling`／`none`（和其他 `name_spelled`、`place` 欄位一樣）；字數上限不變
- 沒改的：bike-hire、lost-property、tour-booking、hotel-booking、restaurant-booking 的地點類欄位（`workplace`、`meeting_point`、`view`、`room`…），表格要的是一般名詞（aquarium、castle、library），歷來答案也是一般名詞。Section 2～4 不是表格填空或答案是一般名詞，沒有這類欄位
- 為什麼改類型不改指示：類型改了，拼字變成程式檢查得到的要求（V8），不靠 AI 自發；指示的寫法「`word` 型專有名詞也要拼」要 AI 自己判斷什麼算專有名詞，程式查不到。代價：這些欄位算進專有名詞題數上限（V15，每套最多 1 題、偶爾 2 題），抽到的機率稍降；種子 1～50 的抽題基準有 7 筆變了：6 筆換了欄位／陷阱，種子 20 只換了選角（branch 改型後要有人拼字，B 的聲音跟著換）（`tests/fixtures/section1-draw-baseline.json`）
- **舊題組**：主題有快照的題組不受影響，`status` 照樣是最新；`topic-usage car-rental`（等 5 個主題）會列出用舊版主題的題組。沒有快照的舊題組會標過期。新抽的題才會照新類型

**重跑**：同一套 `s1-car-0003` × 2 次。複本的主題快照換成新版、骨架 q05 改 `name_spelled`（`accept skeleton` 記下），`run --from plan --until ai_review --force --text claude`。明細：[measure-fix.csv](measure-fix.csv)、[review-gate-fix.csv](review-gate-fix.csv)

| 題組 | 呼叫 | 總 token | q05 | V 擋下 | B1 | AI 審稿 |
|---|---|---|---|---|---|---|
| 修正後 S1#1 | 7 | 52,570 | Calder House，C-A-L-D-E-R | V9（重寫 1 次過） | 0 | 擋 1 次（q06 small hatchback 是可接受答案的問題，補答案後過）；最後沒有 warn |
| 修正後 S1#2 | 6 | 48,708 | Belgrove Hotel，B-E-L-G-R-O-V-E | V9（重寫 1 次過） | 0 | 沒擋；最後沒有 warn |

- **住宿名稱 2／2 有拼**，AI 審稿沒有再報拼字
- **V11 擋下 0**、**旁邊名詞也填得進 0**：改善還在
- 兩套都多了一次 V9 重寫（相近數字沒在兩輪內出現，#308 改之前也有），S1#2 另有 1 次 plan 格式錯（可接受答案「the Belgrove Hotel」超過 2 字，#320 的檢查擋下，自動重寫）。所以這 2 套平均 50.6k token，比前面那 2 套（36.2k）多；和改名稱欄位無關
- S1 最後結論：2 套都沒有 warn 以上的發現，`pass`（改之前 2 套都停下、第一版 2 套 `needs_human`）
- 花費 101,278 token，超過這次給的 0.1M 上限 1,278（第 2 套跑完才超過，沒有再跑）

## 驗收條件逐條對照

| AC | 結果 | 證據 |
|---|---|---|
| AC-1 V11 擋下次數下降 | ✅ 3 → 0 | 上表；`measure-after.csv` 的 `v_blocks` |
| AC-2 S1 審稿因「旁邊名詞也填得進」擋下次數下降 | ✅ 2 → 0 | `review-gate-after.csv`（S1 沒有任何擋下項目）；改之前見 design〈量測〉 |
| AC-3 品質不降 | ✅（修正後） | 其他 V 規則持平、盲答 6／6（重跑 2／2）；第一版的 S1 住宿名稱不拼是這次指示改動引起的回退，同一張把專有名詞欄位改成要拼字，重跑 2／2 有拼、S1 結論 `pass` |
| AC-4 每套總 token 前後比較 | ✅ 47,304 → 39,833（−16%） | `measure-after.csv`、#308 `measure-effort.csv` |

## 驗證

- `uv run pytest -q`：1102 passed（修正後）
- `uv run ruff check .`：All checks passed
- 舊題組影響：S1 題組的 script 顯示「script prompt 已改」（過期）；S2～S4 不變（見 design〈指紋與舊題組〉）。主題改動只影響新抽的題，見上

## 建議

採用 A＋C＋專有名詞欄位修正。V11 擋下 3 → 0、S1 審稿名詞問題 2 → 0、每套總 token −16%（第一輪 6 套），盲答和其他 V 規則沒變差；住宿名稱不拼的回退已修，重跑 2／2 有拼。
