# Design: 選擇題被 AI 審稿擋下時，問題在選項就退回 plan 重抽

**來源**：issue #302 的驗收條件（判級 `build`：不寫 spec，要寫 design）。

| 編號 | 驗收條件 |
| --- | --- |
| AC-1 | AI 審稿擋下的原因屬於選項本身時，退回 plan 重抽；屬於稿子時，照舊重寫稿子 |
| AC-2 | 重抽、重寫各有次數上限，到上限就停下給人處理 |
| AC-3 | 次數和原因記在 meta.json／events.jsonl，`stats` 看得到 |
| AC-4 | 補測試；原有測試全部通過 |

判級要求 design 決定兩件事：**怎麼判斷問題出在選項還是稿子**（見〈做法 1〉）、**上限幾次**（見〈做法 2〉）。

## 現況與問題

`src/orchestrator.py` 的 `_review_gate`（AI 審稿完、有 `ambiguity`／`consistency` warn 以上的發現時）：

```python
if _is_choice_set(d):
    talk = gate          # 單選、配對的答案是字母，沒有可補的寫法：一律重寫稿子
```

選擇題（Section 2、3）被擋下時，**不管原因，一律重寫稿子一次**，重寫後再審還是擋就停。`design-choice-matching.md:20` 也只寫「被擋下：一律重寫稿子」。但選擇題的題幹、選項、配對選項框、正確字母和題目卷（`paper.json`）都是 plan 出的（`paper` 從 plan 組出來），稿子重寫修不到。#283 review（`review-20261126-01.md:32`）指出這跟當初主管定的「重抽或重寫各最多兩次」不一樣。

### 實例（`.team-worktrees/qg-accept/results/sets/`）

1. **`s2-volunteer-0001`：題目卷本身的問題，重寫稿子修不到，換一次審稿就放過了。**
   第一次審稿報 `consistency` warn（整份）：題目卷 q01、q03、q05 用美式拼法 `center`，標題和對話是英式 `Centre`。程式照規則重寫稿子一次（`meta.retries.script = 1`、`review_rewrites.script = 1`）。第二次審稿把同一件事降成 `info`，就放行了；但 `paper.json` 到現在還是 `center`（`Why does the center need more volunteers this year?`）。問題在 plan，重寫稿子不可能修好，這次是靠審稿不穩（#309 的主題）才過。
2. **`s2-volunteer-0002`：配對選項框設計有問題，最後是人手動重抽。**
   審稿報 q10 `ambiguity` warn：沒用到的選項 C `currently has too many volunteers` 跟對話的 `the current team of drivers covers all the journeys comfortably` 太接近，強的考生可能選 C。重寫稿子之後，人手動重出 plan（`responses/plan.20261126-064853.bak.json` → 新的 `plan.json`），新的選項框整組換掉（`needs a driving licence`、`has a waiting list`…），沒有 C 那種近似選項。這正是 AC-1 要自動做的事。
3. **`s3-study-0002`**：第一次審稿之後，人手動整套重出 plan（events.jsonl 在審稿後約 27 分鐘有一行 `generate plan`，備份 `plan.20261126-071012.bak.json`），接著重寫稿子、驗證、再審。也是要回 plan 時只能人工介入。

結論：選擇題被擋下時，原因可能在**稿子**（沒把干擾選項排除乾淨、證據不夠）或**選項／題目卷**（兩個選項意思重疊、選項靠常識就能選、題目卷用字錯）。前者重寫稿子修得好，後者只能回 plan。

## 做法

### 1. 怎麼判斷問題在選項還是稿子：被擋下時另外問一次 AI（新增 `choice_fix`）

被擋下、而且是選擇題時，把被擋的意見交給一個小的 AI 步驟判斷每一條要改哪一邊，跟填空題的 `answer_fix`（判斷「答案清單」還是「對話」）同一個位置、同一個形狀：

- 新增 `src/steps/choice_fix/__init__.py`、`src/steps/choice_fix/prompt.md`（英文；Section 2、3 共用一份，題型由題目卷本身看得出來，不另做 `prompt.s2.md`／`prompt.s3.md`）。**不是流程步驟**，不進 `STEPS`、不進指紋鏈，跟 `answer_fix` 一樣由 `_review_gate` 直接呼叫。
- prompt 給：題目卷（`ai_review._form`，含選項）、逐字稿、答案（字母＋選項文字）、被擋的意見（含 `suggestion`）。
- 每一條回 `fix_in`：
  - `"questions"`：要改題幹、選項、配對選項框、正確字母或題目卷的字才修得好。例：兩個選項意思重疊；某個選項靠常識或題幹就能選；沒用到的配對選項跟某一項的內容太接近，怎麼改對話都難以排除；題目卷自己用字前後不一（實例 1 的 `center`）。
  - `"transcript"`：題目、選項、字母都不動，只改說的內容就修得好。例：干擾選項沒被排除、證據句不夠明確、對話前後矛盾。
  - 附一句 `reason`（英文），記進 events 當「原因」（AC-3）。
- **拿不準、沒回、格式不對一律當 `"transcript"`**：重寫稿子比重抽便宜，而且這是現在的行為；判錯了，下一次審稿還是會擋，那時再判一次，重抽的額度還在（見做法 2）。
- 呼叫 AI 失敗（`ProviderError`）：跟 `answer_fix` 一樣停下來（結束碼 1），訊息說判斷失敗。
- 用量照 `answer_fix` 的做法在 events.jsonl 記一行 `generate`（`kind: "choice_fix"`），`usage.py` 的 `ORDER` 加 `choice_fix`。`_generate_logged` 從 `answer_fix` 搬到共用的地方（兩處用同一份，不複製）。

不採用的方案見〈決定紀錄〉1、2。

### 2. 上限：重抽 1 次、重寫 1 次，各自計算

選擇題被擋下的處理（`_review_gate` 的選擇題分支）：

1. 先看還有沒有額度：重抽、重寫的額度都用完 → 直接停，不呼叫 `choice_fix`（省一次呼叫）。
2. 呼叫 `choice_fix`，把被擋的意見分成「選項」「稿子」兩邊。
3. **有任何一條在選項那邊**：
   - 重抽額度還有 → **重抽**：寫 `prompts/plan.feedback.md`（被擋的全部意見，兩邊都附，因為稿子會整份重寫；加上舊的 plan 回覆），舊回覆改名留著，自動重出 plan，接著從 `paper` 跑到 `ai_review`（題目卷、稿子、驗證、盲答、比對、再審）。重出的 plan 有程式抓得到的問題時照舊走 `_auto_replan`（它會換成自己的回饋，回饋裡的「上一次回覆」已經是照審稿意見改過的版本）。成功後刪掉 `plan.feedback.md`。
   - 重抽額度用完 → 停（稿子那邊還有額度也不重寫：重寫修不到選項）。
4. **全部在稿子那邊**：重寫額度還有 → 照現在的做法重寫稿子（`_rewrite_script`，回饋要求保留每個答案），從 `validate` 跑到 `ai_review`；用完 → 停。
5. 停下來時列出被擋的意見、每條判在哪一邊、哪個額度用完，以及手動處理的指令：選項那邊 `run <set> --from plan --force --text claude`，稿子那邊 `--from script --force`，確認沒問題 `accept <set> ai_review --note "理由"`。

上限 `REVIEW_REDO_LIMIT = {"plan": 1, "script": 1}`，放在 `core/meta.py` 旁邊的 `MAX_RETRIES`。**一次 `run` 最多多審兩輪（1 次重抽＋1 次重寫），最壞共 3 次審稿。** 重抽後稿子是新的，但重寫額度**不歸零**（不然上限就不是上限）。

額度怎麼數：跟現在的 `review-rewritten`／`review-final` 一樣放在這次 `run` 帶著的旗標（`review-replans`、`review-rewrites` 兩個計數），**不從 meta.json 讀**。理由見〈決定紀錄〉5。人工 `run --from plan --force`、`--from script --force` 或 `--from ai_review --force` 重來時額度重新算，這是人明確要求的。

**填空題（Section 1、4）不改行為**：`answer_fix` 補答案、重寫對話 1 次、重寫後還能補 1 次答案的規則照舊；只加做法 3 的記錄。

### 3. 次數和原因記在哪（AC-3）

- **meta.json**：沿用現有欄位。重抽一次呼叫 `count_rewrite(d, "plan")`（`retries.plan` 和 `review_rewrites.plan` 各加 1），重寫照舊 `count_rewrite(d, "script")`。`status` 原本就印「重寫次數 plan N / script M」，不用改；`review_rewrites` 讓驗證沒過的 2 次重寫額度不被扣（`retry_allowed` 已經這樣算）。
  注意：重抽後從 `paper` 跑到 `ai_review` 會用 `--force` 跑 script，`reset_retries(script)` 會把 script 的次數歸零（#297 的規則：重做的那一步重新算），所以 meta 記的是「這一版」的次數；**完整歷史看 events**。
- **events.jsonl**：每次自動處理（和到上限停下）追加一行，`step: "review_redo"`：
  ```json
  {"at": "…", "step": "review_redo", "code": 0, "seconds": 0, "redo": "plan",
   "findings": [{"question_id": "q10", "category": "ambiguity", "fix_in": "questions", "reason": "…"}]}
  ```
  `redo` 是 `plan`（重抽）、`script`（重寫）或 `stop`（到上限停下，`code: 1`，另帶 `limit`：`"plan"` 選項的問題但重抽額度用完、`"script"` 稿子的問題但重寫額度用完、`"all"` 兩個額度都用完（不呼叫 choice_fix，`findings` 的 `fix_in` 是 `null`））。填空題的重寫稿子也記一行（`fix_in` 取自 `answer_fix` 的判斷）；填空題到上限停下也記 `stop`（重寫過還有對話問題 `limit: "script"`、補完答案的最後一次審稿還擋 `limit: "all"`，review-20261127-01 建議 2）。手動模式停下不算到上限，不記。兩種題組的統計才一致。
- **`stats`**：`events.summarize` 加 `review_replans`、`review_rewrites`、`review_stops` 三個計數，`format_summary` 加一行「AI 審稿擋下後：重抽 plan N 次、重寫逐字稿 M 次、到上限停下 K 次」。`review_redo` 不進「步驟　次數　失敗」那張表（它不是步驟，`code: 1` 算失敗會誤導）。
- **`review-report.md`**：選擇題被擋過的，加一段〈問題在哪一邊〉，從 events 讀最近一次 `review_redo` 的 `findings`（填空題原本從 `answer_fix.json` 讀，不動）。

### 4. 跟 #309 的關係

#309（分支 `feat/309-next`、worktree `qg-309`，擱置中、沒合併）改了審稿之後的流程：`review_followup.json` 記曾被擋的意見、重審要 AI 逐條確認修好（`earlier_resolutions`）、同一條連續 2 次沒關就熔斷（`needs_human`），`build_report` 的 `gate` 會多帶舊意見（`fu.as_finding`，有 `earlier`、`status`）。

**#302 不依賴 #309**：在 main 上照現在的 `_review_gate` 做，`gate` 是什麼就分什麼。下面寫的是 #309 合併後的假設。

| 項目 | #309 合併後 | 只有 #302 |
| --- | --- | --- |
| 熔斷的舊意見 | `gate` 裡有 `status == "needs_human"` 就直接停（#309 加在 `_review_gate` 開頭的條件），**在選擇題分支之前**，不呼叫 `choice_fix`、不重抽。#302 保留這個順序 | 沒有這種意見 |
| 舊意見一起分邊 | 舊意見跟新發現同一個格式，一起交給 `choice_fix` 判斷；重抽的回饋也附上 | — |
| 重抽之後的舊意見 | 重抽就是 #309 說的「整套重出」（plan 指紋變了）：舊意見留著（`open`），下一次審稿要 AI 逐條確認；熔斷的退回 `open`（#309 決定紀錄 30）。題號指的可能已經是新的題目，由 AI 用新的引用判斷修好沒，#309 的引用核對照樣把關。#302 不另外關掉舊意見 | 重抽後只看新的審稿 |
| 哪些檔案變了才算修好（`FIX_SIDES`） | `ambiguity` 看 plan／answer_fix／script／paper；`consistency` 看 script、paper。選擇題的題目卷是 plan 組出來的，重抽一定改到 paper，選項那邊的 `consistency`（實例 1）也關得掉，不用改 `FIX_SIDES` | — |
| 上限 | #302 一次 `run` 最多多審 2 輪；#309 的熔斷要「連續 2 次重審沒關」，所以最多在第 3 次審稿時熔斷，跟 #302 的上限同時到，兩邊都是停下等人，不衝突 | 只有 #302 的上限 |
| V25 | #309 的 V25（可接受答案超字數）只在填空題，選擇題沒有可接受答案，跟 #302 沒有交集 | — |

**會衝突的地方**（誰後合併誰處理，都是小衝突）：

1. `src/orchestrator.py` `_review_gate`：#309 改了 `if not is_auto(flags) or flags.get("review-final") ...` 那一行（加熔斷條件），#302 改緊接著的 `if _is_choice_set(d): talk = gate`。解法：保留 #309 的停止條件在前，選擇題分支接在後面。
2. `src/orchestrator.py` `_auto_replan`：#309 改了 `plan_problems(...)` 的參數（多傳 `limit_of(...)`）。#302 **不改** `_auto_replan`，只呼叫它；重抽的程式另寫一個函式，避開這個 hunk。
3. `src/core/report.py` `to_markdown`：#309 在〈AI 發現〉前加〈曾被擋的意見〉，#302 在〈問題在哪一邊〉附近加選擇題那段。不同位置，可能要手動接。
4. `README.md` 第 285 行那段（AI 審稿結論）：#309 在它後面插兩段，#302 要改第 121、285、294 行。可能有相鄰衝突。
5. 測試：#309 的 `tests/test_review_followup.py:231` 直接呼叫 `_review_gate`（填空題）；#302 改的是 `tests/test_auto.py` 的 `gate` fixture。合併後兩邊的測試都要再跑一次。

## 任務

- [x] T1：`choice_fix`：判斷被擋的意見要改選項還是稿子
  - 影響：新增 `src/steps/choice_fix/__init__.py`、`src/steps/choice_fix/prompt.md`；`_generate_logged` 從 `src/steps/answer_fix/__init__.py` 搬到共用模組；`src/core/usage.py`（`ORDER` 加 `choice_fix`）；新增 `tests/test_choice_fix.py`
  - 驗證：prompt 裡有題目卷（含選項）、逐字稿、字母和選項文字、每條意見和建議；回覆 `questions`／`transcript` 照收；沒回、格式不對、不認得的值都當 `transcript`；events.jsonl 有 `kind: "choice_fix"` 的 `generate` 一行；`ProviderError` 往上丟
  - 對應：AC-1
- [x] T2：`_review_gate` 的選擇題分支：選項那邊重抽、稿子那邊重寫，各有上限
  - 影響：`src/orchestrator.py`（新增重抽函式：寫 `plan.feedback.md`、舊回覆改名、重出 plan、失敗時走 `_auto_replan`、`count_rewrite(d, "plan")`、從 `paper` 跑到 `ai_review`；旗標 `review-replans`、`review-rewrites`；停下的訊息）；`src/core/meta.py`（`REVIEW_REDO_LIMIT`）；`tests/test_auto.py`（`gate` fixture 加假的 `choice_fix`）
  - 驗證：`tests/test_auto.py` 新案例：選項那邊 → 回饋寫進 `plan.feedback.md`（有 message、suggestion、舊回覆），接著跑 `("paper", "ai_review")`，旗標 `review-replans == 1`；全部在稿子那邊 → 跟現在一樣重寫、跑 `("validate", "ai_review")`；重抽額度用完、還有選項那邊的意見 → 停、不重寫；兩個額度都用完 → 停、沒呼叫 `choice_fix`；`choice_fix` 失敗 → 結束碼 1；手動模式照舊停。原有 `test_gate_*` 不改就通過（填空題行為不變）
  - 對應：AC-1、AC-2
- [x] T3：記錄：events.jsonl 的 `review_redo`、meta.json 的次數、`stats`、審稿報告
  - 影響：`src/orchestrator.py`（重抽、重寫、停下各記一行 `review_redo`）；`src/core/events.py`（`summarize`、`format_summary`）；`src/core/report.py`（選擇題的〈問題在哪一邊〉）；`tests/test_events_doctor.py`、`tests/test_auto.py`
  - 驗證：假 events 算出重抽／重寫／停下的次數，`stats` 印出那一行，`review_redo` 不在步驟表；重抽後 `meta.json` 的 `retries.plan`、`review_rewrites.plan` 是 1，`retry_allowed(meta, "plan")` 不受影響；報告列出每條意見判在哪一邊
  - 對應：AC-3
- [x] T4：整段跑一次（假 claude）：Section 2 題組審稿擋下、判在選項 → 重抽 → 再審通過
  - 影響：`tests/test_auto.py` 或 `tests/test_choice.py`（用 `tests/fake_claude.py` 的佇列：plan、script、blind、ai_review（擋）、choice_fix（questions）、plan、script、blind、ai_review（乾淨））
  - 驗證：結束碼 0；`responses/` 有 plan 的備份；`plan.feedback.md` 已刪；events.jsonl 有一行 `review_redo` `redo: "plan"`；第二次 plan 的 prompt 帶著審稿意見
  - 對應：AC-1、AC-3、AC-4
- [x] T5：文件：README、`design-choice-matching.md:20`
  - 影響：`README.md`（第 44 行 `USAGE` 對應的說明、第 121、285、294 行、`stats` 那一列）；`src/orchestrator.py` 的 `USAGE`；`docs/283-*/designs/design-choice-matching.md:20` 改成「被擋下：先判斷問題在選項還是稿子，選項重抽 plan 1 次、稿子重寫 1 次（#302）」
  - 驗證：讀過；`uv run pytest -q` 全部通過
  - 對應：AC-1、AC-2（把行為寫清楚）
- [x] T6：驗收：`uv run pytest -q` 全部通過；`uv run ruff check` 沒有新問題
  - 影響：—
  - 驗證：測試數比 main 多、沒有失敗
  - 對應：AC-4

### 產出前對照
- 未被任務負責的 AC：無（AC-1：T1、T2、T4；AC-2：T2；AC-3：T3、T4；AC-4：T1–T4 的測試、T6）
- 對不到 AC 的任務：無。T3 順手記填空題的重寫，是 AC-3「`stats` 看得到」的一部分（兩種題組的統計口徑要一致），不算超出範圍

## 測試方式

- **單元（不呼叫 AI）**：`tests/test_choice_fix.py`（prompt 內容、回覆解析、預設 `transcript`）、`tests/test_auto.py` 的 `gate` fixture（把 `choice_fix`、`run_step`、`run_stages` 換成假的，只測怎麼決定：跑哪一段、帶什麼旗標、回饋寫了什麼、什麼時候停）、`tests/test_events_doctor.py`（stats）
- **整段（假 claude）**：T4，用現有的 `tests/fake_claude.py` 佇列，不花額度
- **既有測試**：`tests/test_section1_unchanged.py`、`tests/test_golden.py`、原有 `test_gate_*` 都不改就要通過
- **這次不實跑真的 claude**：判斷準不準要等之後量產 Section 2、3 時看 events 的 `review_redo` 和 `choice_fix` 的 `reason`

## 會不會讓現有題組過期

**不會。**

- 沒有改任何流程步驟的指示檔（plan、script、blind、ai_review 的 `prompt*.md` 都不動），沒有新增指紋鏈的檔案：`choice_fix` 不在 `STEPS`，結果只記在 events.jsonl，不寫進題組的 json（不像 `answer_fix.json` 會讓審稿過期）
- `meta.json` 沒有新欄位（沿用 `retries`、`review_rewrites`）
- 現有 Section 2、3 題組（`s2-volunteer-0001～0003`、`s3-study-0001～0002`）和用它們合成的完整考卷照舊可用；舊題組的 events 沒有 `review_redo`，`stats` 照舊算（0 次）

刻意不改 `ai_review/prompt.s2.md`、`prompt.s3.md` 的原因見〈決定紀錄〉1：改了會讓上面 5 套的審稿過期，完整考卷的 `ai_review_verdict` 也會跟著變。

## 風險

- **`choice_fix` 判錯**：把選項的問題判成稿子 → 白重寫一次，下一輪還是擋，那時重抽額度還在，會再判一次；把稿子的問題判成選項 → 多花一次重抽（plan＋script＋盲答＋審稿約 4 次呼叫，比重寫多 1 次），但題目也會換成新的，結果不會變差。拿不準時偏向稿子
- **重抽之後整份換掉**：題目、選項全換，前面被擋的那幾題「修好沒」無從比較；沒有 #309 時只看新的審稿。這跟人手動 `--from plan --force`（實例 2）一樣，可以接受
- **重抽後的新題目可能有新問題**：重寫額度不歸零，所以新題目的稿子問題還能重寫 1 次；再擋就停。上限壓住費用，代價是有些題組要人看
- **審稿不穩（#309 的主題）**：實例 1 那種「換一次審稿就放過」#302 改不了。#302 只負責「判在選項時走對的路」；#309 合併後，舊意見要逐條確認修好，兩者互補
- **跟 #309 的合併衝突**：見〈做法 4〉，都是小衝突，誰後合併誰處理

## 決定紀錄

| # | 決定 | 理由 |
| --- | --- | --- |
| 1 | 分邊用另外一次 AI 呼叫（`choice_fix`），不在 AI 審稿的發現裡加 `fix_in` 欄位 | 加在審稿 prompt 不用多呼叫一次，但 `ai_review/prompt.s2.md`、`prompt.s3.md` 一改，現有 5 套 Section 2、3 的審稿都會過期，完整考卷的審稿結論也會變；而且審稿是「獨立找問題」，再要它決定怎麼修會分散注意。`choice_fix` 只在被擋下時才呼叫（少見），跟填空題的 `answer_fix` 同一個位置、同一個形狀，好懂 |
| 2 | 不用程式規則分邊（例如「`ambiguity` 一律重抽」） | 實例 2 的 q10 是 `ambiguity`，審稿的建議是改稿子，但人最後選擇重抽；實例 1 是 `consistency`，卻在題目卷。類別分不出是哪一邊，要看內容 |
| 3 | 拿不準、格式不對都當稿子的問題 | 跟現在的行為一樣、比較便宜；判錯了下一輪還能重抽（額度分開算） |
| 4 | 上限：重抽 1 次、重寫 1 次，各自計算，重抽後重寫額度不歸零 | 一次 `run` 最多多審 2 輪、最壞 3 次審稿，費用有上限；填空題的審稿重寫也是 1 次，兩邊一致；跟 #309 的熔斷（連續 2 次）同時到。主管原本定的「各最多兩次」列在〈待 Marsen 決定〉1 |
| 5 | 額度放在這次 `run` 的旗標，不從 meta.json 讀 | 跟現在的 `review-rewritten`／`review-final` 同一套做法；meta 的次數會被 `--force` 歸零（#297），拿來當額度要再加一套「內部重做不歸零」的規則，太繞。停下後人重跑同一行不會自己再審（審稿已是最新，`decide` 會略過），不會無限重試 |
| 6 | 次數沿用 `retries`、`review_rewrites`，原因記在 events.jsonl 的 `review_redo`，meta 不加新欄位 | meta 已經有次數（`status` 看得到），完整歷史本來就是 events 的工作（只追加）；meta 加清單會越長越大 |
| 7 | 重抽的回饋附上全部被擋的意見（兩邊都附） | 重抽後稿子整份重寫，稿子那邊的意見也該讓出題的人知道，避免新題目踩同樣的坑 |
| 8 | 有任何一條在選項那邊就重抽，不先重寫稿子 | 重抽會連稿子一起重寫，先重寫稿子再重抽是白花一次 |
| 9 | 重抽不改 `_auto_replan`，另寫函式呼叫它 | 避開跟 #309 在 `_auto_replan` 的衝突；`_auto_replan` 是「程式抓得到的 plan 問題」，跟「審稿意見」回饋內容不同 |
| 10 | `choice_fix` 的 prompt Section 2、3 共用一份 | 判斷規則一樣，題型從題目卷看得出來；分兩份是重複 |
| 11 | 填空題行為不變，只加記錄 | 不在這張的 AC；記錄一起加，`stats` 的數字口徑才一致 |
| 12 | 這次只寫 design，不實跑真的 claude | brief 要求不花額度；判斷準確度等量產時看 events |
| 13 | （Marsen 2026-11-27 核可）上限重抽、重寫各 1 次（`REVIEW_REDO_LIMIT` 各 1） | 照〈待 Marsen 決定〉1 的建議 |
| 14 | （Marsen 2026-11-27 核可）#302 先做先合，不等擱置中的 #309 | 照〈待 Marsen 決定〉2 的建議；#309 合併時照〈做法 4〉處理衝突 |
| 15 | （實作）T4 的整段測試只讓 choice_fix 和 plan 走假 claude，重抽之後「從題目卷跑到審稿」換成記錄呼叫 | 要讓假的稿子通過全部驗證規則、盲答、審稿，測試會比被測的東西還大；後半段是現有的 `run_stages`，已有自己的測試。真的整段在驗收實跑（`reviews/acceptance-20261127.md`） |
| 16 | （實作）`_generate_logged` 搬到 `core/events.py` 改名 `logged_generate(provider, kind, prompt, d, flags)` | answer_fix、choice_fix 共用一份；多一個 kind 參數 |
| 17 | （實作）重抽額度用完但還有重寫額度時，仍會先呼叫 choice_fix 判斷 | 判斷之前不知道是不是全在稿子那邊；全在稿子就還能重寫。只有兩個額度都用完才不呼叫 |

## 待 Marsen 決定

已決定（2026-11-27，「#302 可以派下去執行」），兩項都照建議，見〈決定紀錄〉13、14。

1. **上限要 1 次還是 2 次？**（已決定：各 1 次） #283 時主管定的是「重抽或重寫各最多兩次」，這份 design 定各 1 次。
   - **建議：各 1 次。** 理由：重抽一輪約 4 次 AI 呼叫，各 2 次的話一套題被擋時最壞要多審 4 輪（5 次審稿）；而且 #309 合併後同一條意見連續 2 次重審沒修好就熔斷，各 2 次的後半段多半會在熔斷那裡停住，等於白付。填空題審稿後的重寫也是 1 次。要改只改 `REVIEW_REDO_LIMIT` 一行。
2. **#302 和 #309 誰先合併？**（已決定：#302 先合）
   - **建議：不用等，#302 先做先合。** #302 不依賴 #309，衝突都在做法 4 列的五處、都很小；#309 擱置中，先合 #302 可以先解決「選項的問題只能人手動重抽」（實例 2、3）。#309 之後合併時照做法 4 的解法處理 `_review_gate` 那一行，並再跑一次兩邊的測試。

## 待釐清
- [ ] 無
