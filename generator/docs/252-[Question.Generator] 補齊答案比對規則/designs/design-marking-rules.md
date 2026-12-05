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

### 網站計分（Marsen.Learn.English，`src/domain/exam/grading.ts`）

2026-11-11 補。網站交卷時用 `grading.ts` 批改，它和 `answer.py` 是兩份獨立的程式，規則要一致。上面三項改動照樣搬過去：

- `numberWordToDigits`：英文數字從 20 擴充到 999，寫法和 `answer.py` 的 `_spelled_number` 相同。`number_word` 規則也用這個函式，所以 `thirty` 對 `30` 會從錯變成對，和出題工具一致。
- `digits_only`：先去掉開頭的 `£`、結尾的 `pound(s)`；剩下有字母時當英文數字解析，解析不了就判錯。
- `date_equivalence`：考生寫 `日/月` 或 `月/日` 時，兩種讀法有一種對上就算對。不收年份和點號。

放在 Domain 層，純邏輯，先寫測試再改（憲章 II）。測試案例照 `tests/test_marking.py` 的清單搬到 `grading.test.ts`，含反例。

不重算舊成績：2026-11-11 Marsen 確認目前沒有學生作答。

不和 `fix/landing-copy-en` 共用工作區：那條分支 Marsen 還在處理。用 `git worktree` 從 `main` 另開目錄，不切換他的分支。

為什麼不讓兩邊共用一份測試案例檔：要跨 repo 同步檔案，現在只有兩份程式、規則很少改，手動搬就夠。之後再出現兩邊不一致，再考慮。

## 任務

以下只列網站的部分。Question.Generator 的部分已在 `c3058ca` 完成，當時還沒有任務清單。

- [x] T1：在網站 repo 用 `git worktree` 從 `main` 開 `fix/252-grading-rules`，裝好套件
  - 影響：新的工作目錄，不動原本的工作區
  - 驗證：`git worktree list` 看得到新目錄；原工作區仍在 `fix/landing-copy-en`；`pnpm test` 在改動前全過
  - 對應：—（前置工作）
- [x] T2：英文數字認到 999
  - 影響：`grading.ts` 的 `numberWordToDigits`、`grading.test.ts`
  - 驗證：`pnpm test grading`；案例照 `test_number_words`（`twenty-five`、`one hundred and five`、`a hundred` 算對，`hundred`、`ten hundred`、`thirty twelve` 回傳 null）；現有測試「只處理 0 到 20」改成新行為
  - 對應：issue 驗收條件 2；寫法清單第 2、4 列
- [x] T3：價錢收 `£`、`pounds` 和英文數字
  - 影響：`grading.ts` 的 `digits_only`、`grading.test.ts`
  - 驗證：`pnpm test grading`；案例照 `test_digits_only_right`、`test_digits_only_wrong`（`£37`、`37 pounds`、`thirty-seven` 算對；`37 dollars`、`thirty seven people`、電話寫英文算錯）
  - 對應：issue 驗收條件 2；寫法清單第 1、2、3 列
- [x] T4：日期收斜線寫法
  - 影響：`grading.ts` 的 `date_equivalence`、`grading.test.ts`
  - 驗證：`pnpm test grading`；案例照 `test_slash_dates_right`、`test_dates_wrong`、`test_old_sets_with_small_day_accept_both_orders`（`28/5`、`5/28` 算對；`the 28th of May`、`28.5`、`32/5`、`28/5/2026` 算錯）
  - 對應：issue 驗收條件 2；寫法清單第 5、6 列
- [x] T5：整體驗證
  - 影響：不改檔
  - 驗證：`pnpm lint`、`pnpm type-check`、`pnpm test`、`pnpm build` 都過；build 若因本機缺環境變數失敗，照實回報
  - 對應：issue 驗收條件 3
- [ ] T6：開 PR，由 Marsen merge
  - 影響：網站 repo 的 PR
  - 驗證：PR 的 CI 通過
  - 對應：—（交付）

### 產出前對照

來源 story 是舊格式，沒有「驗收條件」段落和 AC 編號，無法逐條對照。改用 issue #252 的三條驗收條件和 story 的寫法清單對照：

- 未被任務負責的：無。issue 驗收條件 1（寫法清單）已在 story 完成；條件 2 的網站部分由 T2 到 T4 負責；條件 3 由 T5 負責。寫法清單 6 列都有任務。
- 對不到的任務：T1、T6，是前置和交付。

## 待釐清

- [x] 網站 `grading.ts` 同步修改，等這邊改完再討論（2026-11-11 決定做，見上方任務）
- [ ] 網站作答頁的提示文字 `digits_only` 現在寫「只寫數字」。改完後 `£37`、`thirty-seven` 也算對，文字不算錯但不完整。這次不改：文字檔 `messages/*.json` 在 `fix/landing-copy-en` 也有改動，會衝突。
