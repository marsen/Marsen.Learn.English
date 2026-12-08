# Design: 自動補上加冠詞的可接受答案

**來源**：[story-20261107-01](../stories/story-20261107-01.md)、[story-20261107-02](../stories/story-20261107-02.md)

## 內容

### 不存進 plan.json

`plan.json` 的指紋改變後，`script` 會過期，`speak` 依賴 `script`，也會跟著過期。所以冠詞寫法不存檔，由程式在需要時算出來。

### 新增函式

`src/core/answer.py` 新增 `article_variants(answer, limit)` 和 `full_key(plan, paper, fixes)`，回傳要補的寫法：

- `type` 不是 `word`：不補。人名（`name_spelled`）、地名（`place`）、數字、日期、電話都排除。
- 答案已經以 `a`、`an`、`the` 開頭：不補。
- 加上冠詞後超過說明的字數上限：不補。
- 其他情況補 `the X`，以及依開頭母音選 `a X` 或 `an X`。
- 大寫開頭（星期、專有名詞）、含數字、`once`／`twice`／`thrice`：不補。
- 結尾是 `s` 的多半是複數，只補 `the X`。少數單字會判斷不準，例如 `bus`。
- 標準答案和每個可接受答案都這樣補。

字數上限和 V5 用同一個來源：題目卷 `instruction` 的 `NO MORE THAN ... WORD`，抽成共用函式。

### 用到的地方

- `src/steps/bundle.py` 的 `answers_with_notes`：成品的 `accepted` 加上這些寫法，網站照現有比對就算對。
- `src/steps/ai_review/__init__.py`：不一條條列出，只在該題附一句規則，否則 AI 會去挑 `a posture` 這種寫法的毛病。這段是程式組的，不改 `prompt.md`，所以 prompt 指紋不變，已完成的 12 套不會過期。

### 不改的地方

`plan.json`、`script.json`、錄音、網站 `grading.ts`。

### 重跑

- 已完成 12 套：只跑 `bundle`。
- 被擋 16 套：跑 `ai_review` 和 `bundle`。

### 測試

- `ceramics`、上限 2：補 `the ceramics`。
- `bus shelter`、上限 2：不補。
- 人名、數字、日期：不補。
- 打包後的 `accepted` 有新寫法，`plan.json` 指紋不變，`check_chain` 的 `speak` 維持 ok。

## 待釐清

- [x] `a ceramics` 這種寫法：結尾是 `s` 的答案只補 `the`。
