# 驗收紀錄 2026-11-27：#302 選擇題被 AI 審稿擋下時，選項的問題退回 plan 重抽

**對象**：分支 `feat/302-next`（rebase 到 `origin/main` `4d419a9`，含 #301、#310）。
**design**：[design.md](../designs/design.md)（Marsen 2026-11-27 核可，上限重抽、重寫各 1 次）。

## 測試

- `uv run pytest -q`：694 passed（main 670 個，新增 24 個）
- `uv run ruff check .`：All checks passed
- 新增：`tests/test_choice_fix.py`（prompt 內容、判斷、拿不準當稿子、用量記錄、失敗、報告段落、假 claude 整段：擋下 → choice_fix → 重出 plan）、`tests/test_auto.py` 的 #302 段（選項 → 重抽、稿子 → 重寫、重抽後還能重寫、各自到上限停下、兩個額度都用完不問 AI、手動模式、判斷失敗、重抽失敗、events 和 meta 的紀錄、填空題的重寫也記）、`tests/test_events_doctor.py`（stats 的計數）
- 原有 `test_gate_*`（填空題）沒有改動，全部通過

## 實跑（真的 claude，模型 `opus`）

為了省額度，不從頭出題、不錄音：把 qg-accept 的兩套題複製到 scratchpad，用舊回覆把 plan、題目卷、逐字稿還原成**第一次審稿當時**的樣子，把那次審稿擋下的意見直接交給 `_review_gate`（第一次的審稿結果從舊回覆讀，之後的審稿都是真的），一路跑到再審。腳本和紀錄在 scratchpad 的 `acc302-scripts/`、`acc302/run-000{1,2}.log`（不進 repo）。

### s2-volunteer-0001（題目卷拼成 `center`）

| 步驟 | 結果 |
| --- | --- |
| 被擋的意見 | 整份 `consistency` warn：題目卷 q01、q03、q05 用 `center`，標題是 `Centre` |
| choice_fix | **選項**：「`center` 印在題目卷上，只改對話修不到考生讀到的字」 |
| 處理 | 退回 plan 重抽（第 1 次），舊回覆改名留著，接著重組題目卷、重寫稿子、驗證通過、盲答全對、再審 |
| 再審 | 還是擋：標題 `Community Centre Volunteer Programme` 跟題幹的 `center`、`driver's license` 不一致 |
| choice_fix | 選項 |
| 結果 | 「選項的問題已重抽 1 次（上限 1 次），重寫稿子修不到」，停下來，列出重出題和 accept 的指令。結束碼 1 |
| meta.json | `retries.plan = 1`、`review_rewrites.plan = 1` |
| events.jsonl | `review_redo` 兩行：`plan`（整份：questions）、`stop`（`limit: plan`） |

**發現（不在 #302 範圍）**：重抽改不到題目卷的**標題**，因為標題來自主題檔（`content.json` 的 `paper_title`），不是 plan 出的。這套題是舊題組，快照的主題沒有國家，講者是美國口音，plan 照美式拼法出題，標題卻是英式。所以停下來等人是對的。現在的主題檔已經有國家（#284），新題組應該不會這樣；舊題組要修就改快照的標題或重選角。

### s2-volunteer-0002（q10 沒用到的配對選項 C 太接近）

| 步驟 | 結果 |
| --- | --- |
| 被擋的意見 | q10 `ambiguity` warn：沒用到的選項 C `currently has too many volunteers` 跟對話的 `covers all the journeys comfortably` 太接近 |
| choice_fix | **稿子**：「講者可以明說小巴的司機剛好夠、不多不少，就能排除 C，不用改選項框或答案」 |
| 處理 | 重寫稿子（第 1 次）→ 驗證通過 → 盲答全對 → 再審 |
| 再審 | 沒有擋的意見，結束碼 0 |
| events.jsonl | `review_redo` 一行：`script`（q10：transcript） |

這一條當初是人手動重抽的。AI 判在稿子那邊，跟審稿人自己的建議一致（審稿建議也是改對話），而且重寫一次就過了，比重抽便宜。設計上「拿不準當稿子」的路也確實可行。

### stats、報告

- `stats <scratchpad>/acc302`：「AI 審稿擋下後：重抽 plan 1 次、重寫逐字稿 1 次、到上限停下 1 次」
- `report`：`review-report.md` 有〈AI 審稿擋下後的處理〉，列出每次處理和每條意見判在哪一邊、原因

### 花費（claude 回報的估計費用，訂閱方案實際扣的是額度）

| 題組 | 呼叫 | 估計費用 |
| --- | --- | --- |
| s2-volunteer-0001 | choice_fix ×3（含一次只判斷不處理的試跑）、plan、script、blind、ai_review | $0.465 |
| s2-volunteer-0002 | choice_fix、script、blind、ai_review | $0.221 |
| 合計 | 11 次 | **$0.686** |

choice_fix 每次約 $0.02–0.03、4 秒。重抽一輪（plan＋script＋blind＋ai_review）約 $0.40；重寫一輪（script＋blind＋ai_review）約 $0.19。

## 每條 AC

| AC | 結果 | 依據 |
| --- | --- | --- |
| AC-1 選項的問題退回 plan 重抽，稿子的問題照舊重寫 | ✅ | 實跑：0001 判選項 → 重抽；0002 判稿子 → 重寫。測試：`test_choice_problem_in_the_options_goes_back_to_plan`、`test_choice_problem_in_the_talk_rewrites_the_talk_once`、`test_blocked_choice_set_goes_back_to_plan_with_the_real_ai_calls` |
| AC-2 重抽、重寫各有上限，到上限停下 | ✅ | 實跑：0001 重抽 1 次後再擋就停。測試：各自到上限、兩個都用完不問 AI、重抽用完不改去重寫 |
| AC-3 次數和原因記在 meta.json／events.jsonl，`stats` 看得到 | ✅ | meta 的 `retries`／`review_rewrites`；events 的 `review_redo`（`findings` 有判在哪一邊和原因）；`stats` 那一行；報告段落 |
| AC-4 補測試，原有測試全部通過 | ✅ | 694 passed、ruff 沒有問題 |
