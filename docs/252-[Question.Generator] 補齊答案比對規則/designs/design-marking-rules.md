# Design: 補齊答案比對規則

**來源**：[story-20261105-01](../stories/story-20261105-01.md)

## 內容

### 比對程式（`src/core/answer.py`）

- `number_word_to_digits`：英文數字從 20 擴充到 999，收 `thirty-seven`、`thirty seven`、`one hundred and sixteen`、`a hundred and six`。`find_in_text` 用的 token 比對不受影響。
- `digits_only`：先去掉開頭的 `£`、結尾的 `pound(s)`；剩下有字母時，當英文數字解析，解析不了就判錯。
- `date_equivalence`：考生寫 `日/月` 或 `月/日` 時，兩種讀法只要有一種對上就算對。只放在 `matches_answer`，不動 `find_dates`，逐字稿比對不受影響。不收年份（`28/5/2026`）和點號（`28.5`），官方例子沒有。

只收 `£`：題庫都是英國情境。

### 日期答案的日要大於 12（`src/steps/plan`）

- plan prompt 的 `date_equivalence` 說明加上這條。
- 檢查放在 `assemble_plan`，不放 validate：validate 失敗只會重寫逐字稿，答案不會變。
- `_auto_replan` 從只處理 `wrong_value` 改成處理 `plan_problems()` 回傳的問題清單，自動附回饋重寫，最多 2 次。
- 舊題組的 plan 已組好，不受影響。

### AI 審稿（`src/steps/ai_review/prompt.md`）

依新規則更新 #251 寫進去的規則描述。

### 為什麼不用其他方案

- 改題庫讓價錢用 `number_word`：舊題組不受益，用到的主題都會被標過期（Story 已決定）。
- 新增比對規則：要改 `set.schema.json` 和網站，上傳會先壞。

### 測試

- 單元測試：寫法清單每一列，加上會被誤收的反例（電話寫英文、`28.5`、`32/5`、`the 28th of May`）。
- plan：日小於等於 12 被擋，自動重寫。
- golden：`answer.json` 預期會有變動的案例，逐條確認。

## 待釐清

- [ ] 網站 `grading.ts` 同步修改，等這邊改完再討論
