# Design: 完整考卷給老師看之前的修整

**來源**：issue #284（判級 `build`：寫 design 的任務段，不寫 spec）。格式（3.0、`exam.schema.json`）不動；Section 1 的 `prompt.md`、`blind/prompt.md` 不動。流程照 #283 的 `design-choice-matching.md`。

## 任務

- [x] T1：播報跟著情境變。主題檔的情境可帶 `announce`；`speak` 依「情境 → 主題 → 預設」讀。`volunteer-programme` 兩個情境各一句，講者說明不寫死「新志工」；`s2-volunteer-0001` 的 `content.json` 同步後 `accept skeleton`
  - 驗證：`tests/test_choice.py` 的播報測試
- [x] T2：放寬 Section 2、3 寫稿指示第 6 條：每題最多點名否定一個錯的選項，另一個靠內容排除；答案換句話說、位置前後變化。保留「只有一個答案說得通」「不得說出讓錯的選項也成立的話」。稿子一律英式拼法
  - 驗證：`tests/test_choice.py` 檢查指示的關鍵句
- [x] T3（第 3 輪手改 q10 後，剩 t3/t9 前後矛盾由 Marsen 2026-11-18 放行）：Section 2 重寫稿子（plan 不動），驗證、盲答、AI 審稿，整段重錄
- [x] T4：Section 4 開場第 1 段手改成大學講課；`prompt.s4.md` 加「開場要像大學講課」；只重錄第 1 段
- [x] T5（四段合成 `s1-tour-0002`：40 題、27.2 分鐘、快取 140／140）：四段 `exam` 重新合成：快取命中、題號 1–40
- [x] T6：AI 審稿擋下後的自動重寫記進 `retries.script`；README 寫明選擇題答案唯一主要靠盲答和 AI 審稿
  - 驗證：`tests/test_auto.py`
- [x] T7（有時間才做；團隊 3/5 回報、驗收紀錄確認完成並通過）：Section 3 第 8、10 題只改題幹和選項，稿子不動

## 拼法和用詞（Marsen 2026-11-18）
> 已被 [design-locale-host](design-locale-host.md) 的 L3（國家、Host、用詞、拼法寫進寫稿、出題的說明，拼法跟著國家）取代，下面是原本的決定，照 design-locale-host 做。

拼法：題目卷和逐字稿整份英式。用詞：每個講者照自己的身分和口音；同一樣東西沿用先說出的詞。寫在 Section 2、3、4 的寫稿指示；Section 1 的 `prompt.md` 不動。

## 這次不做
補錄音快取做成正式指令；Section 2、3 補主題；plan 指示（`plan/prompt.s2.md`、`s3.md`）仍寫「每個錯的選項怎麼被提到又排除」，寫稿指示第 6 條明寫以它為準，plan 指示留給量產前一起改。（plan 指示這一項已由 [design-locale-host](design-locale-host.md) 的 L5 做掉：plan 指示改成只點名一個誘答。）
