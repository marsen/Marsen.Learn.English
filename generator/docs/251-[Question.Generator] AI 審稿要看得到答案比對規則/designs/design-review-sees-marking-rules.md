# Design: AI 審稿看得到答案比對規則

**來源**：[story-20261105-01](../stories/story-20261105-01.md)

## 內容

### 做法

只改 AI 審稿的 prompt，不新增步驟，不改輸出格式。

1. `src/steps/ai_review/__init__.py`：答案清單每題加上 `marking=<answer_policy>`。
2. `src/steps/ai_review/prompt.md`：
   - 新增「How answers are marked」一節，說明四種比對規則。
   - 檢查項目 1 補上：規則已經接受的寫法不算缺少，不要報；正確但被規則判錯的寫法要報。

### 規則描述（都用 `matches_answer` 實測過）

| 規則 | 判對 | 判錯 |
|---|---|---|
| 全部 | 大小寫、多餘空白、彎引號、結尾標點都不影響 | |
| `exact_word` | 等於答案或清單裡的寫法；連字號和空格視為相同 | 清單以外都判錯 |
| `digits_only` | 數字相同；空格、連字號不影響 | `£37`、`37 pounds` |
| `number_word` | 數字，或單一英文數字（`five`） | `twenty-five`、`5 people` |
| `date_equivalence` | `28 May`、`May 28th`、`28th of May`、`28 Sept`，也可以加年份 | `the 28th of May`、`28/5`、`28.5` |

### 為什麼不用其他方案

- 程式過濾 AI 舉的寫法：比較準，但工比較大，也可能用不到。先看只給規則的效果（Story 的業務規則）。
- 把 `matches_answer` 的判定結果逐一列給 AI：無法事先窮舉考生的寫法。

### 開發原則檢查

- 簡單設計：只動 prompt 和一行組字串。
- 規則描述跟程式是兩份，#252 改比對規則時要一起改 prompt。

### 測試

- 單元測試：prompt 有每題的 `marking=`，也有四種規則的說明。
- 實測：重跑 restaurant-0001、tour-0002、customs-0001 的 AI 審稿，比較前後的 warn。

## 待釐清

- [ ]
