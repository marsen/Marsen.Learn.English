# Design: 完整考卷給老師看之前的修整

**來源**：issue #284（判級 `build`：寫 design 的任務段，不寫 spec）。格式（3.0、`exam.schema.json`）不動；Section 1 的 `prompt.md`、`blind/prompt.md` 不動。流程照 #283 的 `design-choice-matching.md`。

## 任務

- [x] T1：播報跟著情境變。主題檔的情境可帶 `announce`；`speak` 依「情境 → 主題 → 預設」讀。`volunteer-programme` 兩個情境各一句，講者說明不寫死「新志工」；`s2-volunteer-0001` 的 `content.json` 同步後 `accept skeleton`
  - 驗證：`tests/test_choice.py` 的播報測試
- [x] T2：放寬 Section 2、3 寫稿指示第 6 條：每題最多點名否定一個錯的選項，另一個靠內容排除；答案換句話說、位置前後變化。保留「只有一個答案說得通」「不得說出讓錯的選項也成立的話」。稿子一律英式拼法
  - 驗證：`tests/test_choice.py` 檢查指示的關鍵句
- [ ] T3（停在第 3 輪，AI 審稿仍擋 q10，見工人自述）：Section 2 重寫稿子（plan 不動），驗證、盲答、AI 審稿，整段重錄
- [x] T4：Section 4 開場第 1 段手改成大學講課；`prompt.s4.md` 加「開場要像大學講課」；只重錄第 1 段
- [ ] T5（先合成 S1＋S3＋S4 驗快取與題號，四段等 T3）：四段 `exam` 重新合成：快取命中、題號 1–40
- [x] T6：AI 審稿擋下後的自動重寫記進 `retries.script`；README 寫明選擇題答案唯一主要靠盲答和 AI 審稿
  - 驗證：`tests/test_auto.py`
- [ ] T7（有時間才做）：Section 3 第 8、10 題只改題幹和選項，稿子不動

## 這次不做
補錄音快取做成正式指令；Section 2、3 補主題；plan 指示（`plan/prompt.s2.md`、`s3.md`）仍寫「每個錯的選項怎麼被提到又排除」，寫稿指示第 6 條明寫以它為準，plan 指示留給量產前一起改。
