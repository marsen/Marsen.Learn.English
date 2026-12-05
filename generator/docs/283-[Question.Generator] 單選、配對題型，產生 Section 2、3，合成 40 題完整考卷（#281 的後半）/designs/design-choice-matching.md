# Design: 單選、配對題型，產生 Section 2、3

**來源**：issue #283 的驗收條件（判級 `build`：補 design 的任務段，不寫 spec）。AC-1 到 AC-6 是 issue 的六條，AC-7、AC-8 是商業主管補的。
**格式不在這裡重寫**：完整考卷 3.0、`choice`／`matching` 區塊、答案規則 `letter` 見 #281 的 `design-full-paper.md` 和 `schema/exam.schema.json`。Section 怎麼在工具裡流動見 #279 的 `design-section4.md`。

## 出題流程怎麼接

步驟和順序不變（抽籤 → plan → 題目卷 → script → 驗證 → 盲答 → 比對 → AI 審稿 → 錄音），只有下面幾處分岔。判斷是不是選擇題的題組：考試設定有 `question_types`（抽籤時）、題目卷有 `blocks`（之後每一步）。

| 步驟 | 做法 |
| --- | --- |
| 內容 | 主題檔只有 `section`、`about`、`announce`（播報的一句話）、`paper_title`、`speakers`、`variants`，沒有欄位池和表格。配方 `content/recipes/section{2,3}.json`、設定 `content/exam-profile-section{2,3}.json`（`question_types`：單選 5、配對 5；每題選項數、配對多幾個選項、看題秒數、`first_question`） |
| 抽籤 | 骨架只排題號、題型（q01–05 `choice`、q06–10 `matching`）、陷阱配額（`paraphrase`／`distractor`）、比對規則 `letter` |
| plan（AI，`prompt.s2.md`、`prompt.s3.md`） | 出標題、題幹、選項、正確字母、每個干擾選項打算怎麼在稿子裡被提到又排除。程式組成 `plan.json`：`answers`（現有格式，`answer` 是字母）、`blocks`（題目卷）、`design`（給寫稿的人看的選項安排，不給考生） |
| 題目卷 | `paper.json`：`{set_id, type: "blocks", title, blocks}`，直接取自 plan。合成時 `exam` 原樣使用 |
| script（AI） | 每個正確選項都有證據句（換句話說，不照抄選項）；干擾選項在附近被提到並排除；第 5 題和第 6 題的證據不能在同一段（中間要停下來看題） |
| 驗證 | V1、V2、V3a、V4、V11、V12、V14、V16 照用；填空專用的 V3b、V5–V10、V13 的欄位池檢查、V17 跳過。新增：V19 選項（字母在選項裡、單選 A–C、配對選項夠多、字母不重複、配對一個選項最多用一次）、V20 選項文字不重複、V21 正確選項的文字原封不動出現在證據句（只警示）、V22 兩個區塊的證據要分得開 |
| 盲答 | `build_blind_prompt` 把選項畫進題目，`blind/prompt.md` 不動；回字母，用 `letter` 比對 |
| AI 審稿 | `prompt.s2.md`、`prompt.s3.md`；題目卷和答案（字母＋選項文字）由程式畫進去 |
| 被擋下 | 補答案（answer_fix）對選擇題不適用。先問 AI（`choice_fix`）每條意見在選項還是稿子：選項的問題退回 plan 重抽，稿子的問題重寫稿子，一次 `run` 各最多 1 次（#302，見 `docs/302-*/designs/design.md`）。原本寫「一律重寫稿子」 |
| 選角 | Section 2 一人（#279 的做法）；Section 3 兩人（現有的兩人選角） |
| 錄音 | 分組：看第一組題 → 聽 → 「Before you hear the rest of the talk／discussion…」→ 看第二組題 → 聽 → 結尾。`build_monologue` 擴成能排多組（一組時輸出和原本一樣） |
| 打包 | Section 2、3 不單獨打包成 2.2（網站要等 #282）；`run` 走到打包那一步會略過並提示用 `exam` 合成。`exam` 照舊用打包前的檢查讀它 |

## 任務

- [x] T1：內容與抽籤（主題各 1 個、配方、設定、`draw` 排單選 5 配對 5） — AC-1、AC-2
  - 驗證：`tests/test_choice.py`；`tests/test_section1_unchanged.py` 不改就通過
- [x] T2：plan、paper、script 的指示檔與組裝 — AC-1、AC-2
- [x] T3：驗證規則 V19–V22、盲答、AI 審稿、被擋下只重寫稿子 — AC-3
- [x] T4：`check_exam` 補「配對一個選項最多用一次」 — AC-3
- [x] T5：錄音分組播報 — AC-2、AC-4
  - 驗證：`tests/test_choice.py`（假模型排出的事件順序）；`tests/test_section4.py`、`tests/test_mixed_audio.py` 不改就通過
- [x] T6：單一題組預覽頁畫得出單選、配對 — AC-4
- [x] T7：實際產生 Section 2、3 各一套，合成 40 題（`exam` 四個題組） — AC-4、AC-7
- [x] T8：README；用網站的檢查程式驗 Section 1 題組 — AC-5、AC-6、AC-8

### 產出前對照
- 未被任務負責的 AC：無
- 對不到 AC 的任務：無

## 這次不做
網站；其他題型；三人選角；量產；Section 1 的 `prompt.md`；notebook 介面；通用的題型框架（選擇題的分岔直接寫在各步驟裡）。

## 待釐清
- [ ] 無
