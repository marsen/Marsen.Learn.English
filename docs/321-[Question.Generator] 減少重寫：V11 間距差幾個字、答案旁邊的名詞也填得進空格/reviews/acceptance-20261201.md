# 驗收紀錄：#321 減少重寫（A＋C）

**對象**：branch `feat/321-fewer-rewrites`
**環境**：Claude Code，`claude-opus-5-5`（盲答 `claude-sonnet-5-5`），`prompt_cache = "5m"`，1a 系統提示，script effort 預設（medium），訂閱方案
**改了什麼**：A 寫稿指示間距寫 35（V11 照樣檢查 25）；C S1 規則 8 補「答案前後兩輪別講另一個也填得進那一列的名詞」。見 [design](../designs/design.md)

## 怎麼量

- 改之前：#308 M 組 6 套（`docs/308-*/reviews/measure-effort.csv`），沒重跑
- 改之後：同樣 3 套 × 2 次，從 qg-accept 複製到 `results/measure-321/<id>-<n>/`（不含錄音），`run <題組> --from plan --until ai_review --force --text claude`
- 2026-12-01 14:22～14:39Z，一次只跑一套，每套跑前 `ps` 確認沒有其他 `python -m src run`、`claude -p`；不錄音、不跑 listen
- 明細：[measure-after.csv](measure-after.csv)（#308 的 `measure.py`，`--since 2026-12-01T14:00Z`）、[review-gate-after.csv](review-gate-after.csv)（`measure_review.py`，每次審稿會擋打包的項目）
- **實際花費 238,987 token**（上限 0.35M）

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
| **每套平均總 token** | **47,304** | **39,831** | **−16%** |
| 每套平均 script 輸出 | 10,289 | 11,238 | +9% |
| 每套平均牌價 | $0.488 | $0.433 | −11%（盲答換 Sonnet 約占 $0.01） |

- 總 token 少的主要原因是重做少：改之前 S1 兩套各 8 次呼叫（V 重寫＋審稿重寫＋補答案），改之後 4～5 次
- script 第一份稿子輸出多約 9%：間距要求變大，稿子也長一點（S1 約 675 → 745 字，還在目標 650～800 內，沒有 V11 長度警示）
- 盲答模型不同（改之前 Opus、改之後 Sonnet）：#308 量過 token 數幾乎一樣（+1%），所以總 token 可以比；牌價差裡約 $0.01／套是盲答換模型
- 每組只有 2 套，這是「看到」的訊號，不是統計證據

## 品質訊號（AC-3）

- **S1 住宿名稱沒拼字母（新看到的）**：改之後 S1 兩套的 q05（Harcourt Lodge、Barton Lodge）都沒拼出字母，AI 審稿各報 1 條 `other` warn（不擋打包，但結論變 `needs_human`）。改之前兩套都有拼（F-E-R-N-L-E-Y、K-E-S-T-R-E-L）
  - 這題的題型是 `word`、陷阱 `none`，寫稿指示是「state it directly once」，不要求拼（規則 12 只管 `name_spelled`、`place`）；V8 也不檢查。改之前有拼是 AI 自己加的
  - 看稿子沒看出和新規則有關（q05 前後沒有因為新規則刪掉的東西），但 2／2 對 0／2，不能排除新規則讓 AI 在答案旁邊講得更少
  - 根本問題是主題把住宿名稱標成 `word`：專有名詞不拼，考生寫不出來。建議另開 PBI（主題的住宿名稱欄位改成 `place`，或 `word` 型的專有名詞也要拼），不在這張修
- S3#1 consistency 擋下：問卷的時間前後矛盾，和間距、名詞規則無關（S3 指示檔沒改，只有間距數字變了）；改之前 S2#2 也有 1 次審稿重寫
- S1#2 的 q06 naturalness warn（客人回應店員沒提過的 hatchback）：對話接話問題，不擋打包

## 驗收條件逐條對照

| AC | 結果 | 證據 |
|---|---|---|
| AC-1 V11 擋下次數下降 | ✅ 3 → 0 | 上表；`measure-after.csv` 的 `v_blocks` |
| AC-2 S1 審稿因「旁邊名詞也填得進」擋下次數下降 | ✅ 2 → 0 | `review-gate-after.csv`（S1 沒有任何擋下項目）；改之前見 design〈量測〉 |
| AC-3 品質不降 | ✅（附一個待追的訊號） | 其他 V 規則持平、盲答 6／6、格式錯 0；S1 最後結論從「停下」變「可以打包」。S1 住宿名稱沒拼字母見上，建議另開 PBI |
| AC-4 每套總 token 前後比較 | ✅ 47,304 → 39,831（−16%） | `measure-after.csv`、#308 `measure-effort.csv` |

## 驗證

- `uv run pytest -q`：1094 passed
- `uv run ruff check .`：All checks passed
- 舊題組影響：S1 題組的 script 顯示「script prompt 已改」（過期）；S2～S4 不變（見 design〈指紋與舊題組〉）

## 建議

採用 A＋C。V11 擋下 3 → 0、S1 審稿名詞問題 2 → 0、每套總 token −16%，盲答和其他 V 規則沒變差。S1 住宿名稱沒拼字母另開 PBI 追。
