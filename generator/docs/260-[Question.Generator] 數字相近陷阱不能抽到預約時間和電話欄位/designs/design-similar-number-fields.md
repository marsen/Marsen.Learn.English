# Design: 數字相近陷阱不能抽到預約時間和電話欄位

**來源**：[story-20261107-01](../stories/story-20261107-01.md)

## 內容

### 題庫

抽籤只會從欄位的 `allowed_traps` 選，所以改題庫就好，抽籤邏輯不變：

- `type` 是 `phone` 的欄位：拿掉 `similar_numbers`。
- 句型有 `o'clock` 的數字欄位：拿掉 `similar_numbers`，加上 `max_value: 12`。

題組有 `content.json` 快照，改題庫不影響已抽好的題組。

### 答案範圍

- `draw`：欄位有 `max_value` 時帶進 slot。
- `plan`：prompt 寫明範圍，`plan_problems` 檢查超過就要 AI 重寫。

### 測試

- 所有主題：電話和 `o'clock` 欄位都不允許 `similar_numbers`。
- 所有主題、所有配方多個種子都抽得出骨架。
- 答案 16、上限 12：`plan_problems` 回報；答案 4：沒問題。

## 待釐清

- [ ]
