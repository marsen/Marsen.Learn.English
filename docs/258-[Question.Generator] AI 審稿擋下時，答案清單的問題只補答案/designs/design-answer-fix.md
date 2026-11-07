# Design: AI 審稿擋下時，答案清單的問題只補答案

**來源**：[story-20261107-01](../stories/story-20261107-01.md)、[story-20261107-02](../stories/story-20261107-02.md)

## 內容

### 不改 ai_review 的 prompt

改 `ai_review/prompt.md` 會讓 prompt 指紋不同，已完成的 12 套都變成過期。所以分類用一個新的小步驟，只在題組被擋時才跑。

### 流程

`_review_gate` 擋下時：

1. `consistency` 和不針對某一題的意見一定是對話問題，不問 AI。其他意見用新的 AI 呼叫（`answer_fix`）逐條判斷，回 `{problem, fix_in: "answers" | "transcript", add: [...]}`。
2. 程式檢查 `add`：只補 `exact_word` 的題目，每個字都要出現在對話裡，字數不超過上限，也不能是陷阱答案。全部不合格的意見改當 `transcript`。
3. 合格的寫入 `answer_fix.json`。
4. 有 `transcript` 的意見：走現有的重寫對話。
5. 全部是 `answers`：不重寫，直接重跑 `ai_review`。
6. 對話只重寫 1 次（`--review-rewritten`）。重寫後再審報出的答案清單問題可以再補 1 次，補完要再審過（`--review-final`），仍有問題就停下來，交給人看。實跑 `bike-0002`、`lost-0002` 時，都是重寫後才冒出新的答案清單問題，所以多這一次。

### 資料放哪

`answer_fix.json` 是獨立檔案，不寫進 `plan.json`，理由同 #257：`plan.json` 一改，`script` 和 `speak` 都會過期。

`full_key(plan, paper, fixes)` 合併 `plan` 的 `accepted`、`answer_fix.json`、#257 的冠詞寫法。`ai_review` 和 `bundle` 都改用它。

### 顯示

`review-report.md` 列出 AI 補上的寫法和每條意見的問題在哪一邊，執行時也會印出來。網站只會在可接受答案看到補上的寫法，不另加欄位，所以 `set.json` 格式不變。

### 重跑

被擋的 16 套，用現有的 `ai_review.json` 走一次新的閘門。

### 測試

- 全是答案問題：不呼叫重寫，`script.json` 不變，`speak` 維持 ok。
- 有對話問題：照舊重寫。
- `add` 的字不在對話裡：不補，改當對話問題。
- `add` 超過字數：不補。
- 補完再審還有問題：不打包，結束碼 1。
- 成品的 `accepted` 有補上的寫法。

## 待釐清

- [x] `answer_fix.json` 被改時：`ai_review` 標過期，要重新審稿。錄音和對話不受影響。
- [x] 只在自動模式跑，手動模式維持停下來等人。
