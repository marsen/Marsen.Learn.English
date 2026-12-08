# 驗收紀錄：#310 證件號碼照稿子寫的分組念

- 日期：2026-11-27（檔名沿用交辦的 20261126）
- 分支：`feat/310-next`（worktree `qg-310`，從 origin/main `53daee8` 開）
- design：`../designs/design.md`

## 用的是哪一套 s1-car-0003

兩套同名，是不同的題組：

| 位置 | 內容 | 和本張的關係 |
|---|---|---|
| `~/Repo/Marsen/Question.Generator/results/sets/s1-car-0003` | 駕照號碼 48215736，t12 只講一次，旁邊沒有講兩位數 | 不受影響（V26 不擋） |
| `.team-worktrees/qg-accept/results/sets/s1-car-0003` | #284 驗收產生；t12～t14 是 8417263／8470263／"Seventeen, not seventy" | **本張實例** |

只複製 qg-accept 那套（連同完整考卷的另外三段 `s2-volunteer-0003`、`s3-study-0002`、`s4-memory-0001`，以及 qg-accept 的 `speech/mixed/slice_cache`）到 `qg-310/results/`、`qg-310/speech/mixed/slice_cache` 來修。兩個原本的位置都沒動。`results/` 不進 git。

## 做了什麼

1. 在複本的 `script.json` 手動補上 `read_as`，逐字稿文字不動：t12 `{"8417263": "84-17-263"}`、t13 `{"8470263": "84-70-263"}`、t14 `{"8417263": "84-17-263"}`
2. 改之前 V26 擋 t12、t13、t14；補上後驗證通過
3. 執行 `accept s1-car-0003 script --note "#310 …"`，再 `run s1-car-0003 --from validate --force --text claude`
4. `exam` 重組四段 → 考卷 `28965331`

### 和計畫不一樣的地方：AI 審稿自動重寫了兩句

計畫是只重錄 t12～t14。重跑 AI 審稿時，q10（leaflets）被歸成 `ambiguity` warn。#284 驗收時同一個問題只是 info，這是 #309 在處理的審稿不穩。現有的自動處理因此重寫了一次對話：

- t2：`I'd like to rent a car` → `I'm hoping to rent a car`
- t28：leaflets 那句改寫（`it was your leaflets … I grabbed one`）；q10 的證據引句也跟著改了（`there were some leaflets…` → `it was your leaflets.`）
- t12～t14 的 `read_as` 和文字都原樣保留
- 再審一次，q07 補了可接受答案 `comprehensive cover`、`comprehensive insurance`（存在 `answer_fix.json`）

結果實際重錄 5 句：t2、t12、t13、t14、t28。另外 38 段命中快取。AI 呼叫：盲答 2 次、AI 審稿 3 次、補答案 2 次、重寫對話 1 次。沒有退回只改 t12～t14 的版本，原因：

- 重寫是現有規則自動做的
- 改動小
- 最後結論是 pass

要退回的話：拿 qg-accept 的 `script.json`，加上第 1 步的 3 個 `read_as` 就是。

## 結果

| AC | 結果 | 依據 |
|---|---|---|
| AC-1 稿子能寫明念法，錄音照著念 | ✅ | `read_as` 欄位、`prep(text, read_as)`；送進引擎的文字（`audio/speech_check.json`）：t12 `… the number on it is eighty-four, seventeen, two six three.`、t13 `So that's eighty-four, seventy, two six three?`、t14 `No, it's eighty-four, seventeen, two six three. Seventeen, not seventy, …` |
| AC-2 寫稿指示要求寫念法，程式沒寫就擋 | ✅ | 答案有長號碼時，寫稿 prompt 由程式接上 `READ_AS_NOTE`；V26（block）。原稿被擋 t12、t13、t14，補上後通過 |
| AC-3 電話、金額念法不變 | ✅ | #250 的 `test_spoken.py` 原測試全過，加了「沒有 `read_as` 時 `prep` 結果一樣」的測試；`read_as` 碰不到電話段、`£` 金額 |
| AC-4 重錄後 t12～t14 聽得到 seventeen／seventy | ⏳ 等 Marsen 試聽 | Whisper 聽到 t12 `84 17 263`、t14 `84, 17, 263. 17, not 70.`，t13 `8470263`（念了 2 次才過）；ASR 沒標出問題（0／43）。AI 審稿 q04 從 warn 變成 info：「t12 reads 8417263 as "eighty-four, seventeen, two six three", t13 … 'seventy', and t14 corrects it」 |
| AC-5 有測試涵蓋分組念法、沒寫念法時擋下、電話金額不受影響 | ✅ | `tests/test_spoken.py`、`tests/test_read_as.py`、`tests/test_speech_check.py`、`tests/test_mixed_audio.py` |

題組結論：`s1-car-0003` 審稿報告 **通過**（示警 0 條）。完整考卷 `28965331`：4 段 40 題，27.4 分鐘，`ai_review_verdict` 是 **pass**。#284 驗收時是 `needs_human`。

### 試聽（AC-4）

- 完整考卷預覽頁：`/Users/marsen/Repo/Marsen/.team-worktrees/qg-310/results/exams/28965331/preview.html`
  - s1-t12 **2:44.4–2:52.2**、s1-t13 **2:52.9–2:57.9**、s1-t14 **2:58.4–3:09.0**
- 單一題組預覽頁：`/Users/marsen/Repo/Marsen/.team-worktrees/qg-310/results/sets/s1-car-0003/preview.html`（時間點同上）
- 成品：`qg-310/results/out/exams/28965331/set.json`、`audio.mp3`；`qg-310/results/out/s1-car-0003/`

## 過期檢查

- `script`、`ai_review`、`blind` 的 `prompt.md` 沒改。指紋 `prompt_hash("script", 1) = 3d812eac072c1e0b`、`prompt_hash("ai_review", 1) = 237cc354e2679cf0`，和 qg-accept 一致。
- 用 V26 掃現有題組：qg-accept 9 套擋 2 套（car-0002 t12、t14；car-0003 t12～t14）；Question.Generator 31 套擋 4 套，清單見下。其他題組不受影響。
- 驗證的指紋不看程式版本，現有題組不會因為 V26 標過期，重新驗證時才會被擋。

## 其他 5 套的修法清單（這次不動，排在 car-0003 試聽通過之後）

| 題組（位置） | 輪次 | 補的 `read_as` | 備註 |
|---|---|---|---|
| s1-clinic-0001（Question.Generator） | t34、t36 | `{"5218": "52-18"}` | t35 的 5280 對話沒講到 80，V26 不要求；建議一起補 `{"5280": "52-80"}`，對比比較清楚 |
| s1-clinic-0002（Question.Generator） | t26、t28；t27 | t26、t28 `{"82716": "827-16"}`；t27 `{"82760": "827-60"}` | "The last part is 16, not 60" |
| s1-hotel-0002（Question.Generator） | t31；t32 | t31 `{"7416": "74-16"}`；t32 `{"7460": "74-60"}` | |
| s1-library-0001（Question.Generator） | t14、t16 | `{"7216": "72-16"}` | t15 的 7260 建議一起補 `{"7260": "72-60"}` |
| s1-car-0002（qg-accept） | t12、t14 | — | 稿子本身前後不一（店員聽成 4-7、60、39，客人說 one-six），補念法修不好，建議重寫稿子：`run --from script --force --text claude`。Question.Generator 那套 car-0002 不受影響 |

每套的步驟：

1. 在複本補 `read_as`
2. `accept <set> script --note "#310 補念法"`
3. `run <set> --from validate --force --text claude`

AI 審稿可能因為 #309 的不穩又自動重寫對話，跟這次一樣。

## 2026-11-27 review 後追加

V26 改成 Section 1 擋下、Section 2～4 只警示（`message_en` 附英文）。測試：同一句 `12000 visitors … twenty years` 在 S2 只 warn、在 S1 照擋。s1-car-0003 是 Section 1，結果不變。

## 測試

- `uv run pytest -q`：603 passed（review 後追加：605 passed）
- `uv run ruff check .`：All checks passed

## AC-4 試聽（2026-11-27）

Marsen 試聽 s1-car-0003 t12～t14（2:44–3:09）：**通過**，聽得到 seventeen／seventy 的對比，更正那句合理。
