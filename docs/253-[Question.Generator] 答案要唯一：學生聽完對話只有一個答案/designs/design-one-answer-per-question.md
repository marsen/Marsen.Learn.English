# Design: 兩個字的答案不再造成多個答案

**來源**：[story-20261105-02](../stories/story-20261105-02.md)

## 內容

### plan：文字題預設一個字

`src/steps/plan/prompt.md` 新增規則 10。字數上限不變，`TWO WORDS` 是上限，答案可以比它短。

### script：後面的字不能單獨講

`src/steps/script/prompt.md` 的要求 8 原本要求用對比限定答案，例如 `not food samples`、`not just any old anniversary`。這會讓後面的字單獨出現，也造成不自然的句子，所以改成「後面的字只能跟前面的字一起講」。

### validate：新增 V17（block）

- 對象：`type` 是 `word`，而且答案有兩個字以上的題目。
- 做法：把每一輪的對話裡的答案、`accepted`、`wrong_value` 拿掉後，搜尋答案的最後一個字，找到就 block。
- 只看最後一個字，因為前面的字通常是修飾語，單獨寫填不進空格。
- 用 block 是為了接上既有的自動重寫：不過就重寫對話，最多 2 次，之後停下來等人處理。不用新增流程。

判斷放在 `src/core/answer.py` 的 `bare_last_word_turns`，跟其他答案比對邏輯放一起。

### 為什麼不用其他方案

- 把短答案加進 `accepted`：plan 寫答案時對話還不存在，要多一個回填步驟，答案放寬後題目也變簡單。
- 改題庫句子：句子寬鬆有助於出題變化，問題在對話，不在句子。
- 只靠 AI 審稿：每次結果不同，這次就漏了 `crumble`。

### 影響範圍

- 舊題組：prompt 改動會讓 script 過期，重跑時才套用 V17。
- 網站：成品格式不變。

### 測試

- 單元測試：`bare_last_word_turns` 的抓到、不抓（一個字、整組講、`wrong_value`、其他字型別）。
- 驗證：V17 是 block，會列出輪次。
- golden：prompt 改動影響 hash、render、chain，逐條確認後更新。
- 實測：從 plan 重跑三套，比較原本 9 題不唯一剩幾題。

## 待釐清

- [ ]
