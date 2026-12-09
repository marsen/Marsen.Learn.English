# Design: 成績頁一題一張卡（手機優先）

**來源**：issue #334 的重點（判級 `build`：寫 design、不寫 spec）。這份 design 也給 #336（成績卡加逐字稿和依據）沿用。

| AC | 內容 |
| --- | --- |
| AC-1 | 成績頁改成一題一張卡：題目、選項內容、你的答案、正解 |
| AC-2 | 以手機為優先排版 |
| AC-3 | 預留逐字稿與依據的位置（#336 用） |

## 決定紀錄

| 要決定 | 選了 | 為什麼 |
| --- | --- | --- |
| 題目文字從哪來 | 結果頁的 use case 讀題組的題目卷（`set.paper`），用現有的 `toSheetPapers` 整理，再照題號對到每一題 | 題目卷本來就是考生看得到的內容，路人也可以送；不用改資料表、不用改作答紀錄 |
| 題目卡的資料形狀 | `QuestionResultView` 加 `prompt: ResultPrompt \| null`、`section: number \| null` | 畫面只管畫；對題號、找段落是 application 的純函式，可單元測試 |
| 填空題的「題目」 | 那一列的文字和空格：這一題的空格畫成「＿＿」標亮，同列其他空格畫成（題號）；那一列沒有文字時，前面補欄位名稱（`label`）；上面小字放分區標題（`Personal details`） | 填空題的題目就是筆記那一列，「Address: ＿＿ ＿＿」光看一個空格看不出在問什麼 |
| 單選的選項 | 全部選項列出來，標出「你的答案」「正解」 | 單選只有 3～4 個選項，看全部才知道錯在哪 |
| 配對的選項 | 不列全部選項（常常 6～8 個，每張卡重複一次在手機上太長）；「你的答案」「正解」寫字母加選項內容（`B — Too expensive`） | 手機優先；看得懂自己選了什麼、正解是什麼就夠 |
| 正解（路人） | 照舊：伺服器沒給正解（`answerKeyVisible` 為 false），卡片上不出現「正解」那一行；單選選項只標你的答案 | 正解本來就不送到瀏覽器（`GetAttemptResult` 已拿掉），這張不改權限 |
| 題組被刪掉 | `prompt` 是 null，卡片只有題號、對錯、你的答案、正解 | #264：刪題組要保留作答紀錄，成績頁照樣能看 |
| 題組被覆蓋上傳 | 開始作答之後題組才上傳（`set.uploadedAt > attempt.startedAt`，`setReplacedSince`）：`prompt`（和 #336 的依據）給 null | 新題目卷不是當時考的那份，配上去會對錯題 |
| 單選選項底色 | 正解綠；你選的看批改結果（答對綠、答錯紅）；`choiceOptionTone` | 路人沒有正解，不能拿「是不是正解」判斷你選的對不對 |
| 完整考卷 | 卡片照 Section 分組，每組上面一個小標「Section n：答對 x / y 題」（原本分數下面的各段清單保留） | 40 張卡一路滑下來找不到位置 |
| 版面（手機優先） | 一欄卡片、寬度滿版，卡片內由上而下：題號與對錯 → 題目 → 選項 → 你的答案 → 正解 → （#336）逐字稿與依據。不用表格 | 手機上表格欄位擠、要橫向捲動；一欄在電腦上也好讀（頁面寬度 `md`） |
| 對錯的顏色 | 卡片左邊框：答對 `accent`、答錯 `destructive`；文字另寫 ✓／✗ 和「答對／答錯」 | 只用 `globals.css` 的 token；不能只靠顏色分辨 |
| 元件 | 新增 `presentation/components/exam/ResultCard.tsx`（`"use client"`），`ExamResult.tsx` 改成畫卡片 | 有翻譯文字的元件一律是瀏覽器端元件（CLAUDE.md） |
| 翻譯 | `result.*` 加卡片用的字，兩語言 key 一致；`colNumber`、`colGiven`、`colExpected` 不再用就刪 | 翻譯檔有測試檢查 key 一致 |

## 內容

### 資料（`src/application/exam/examResult.ts`）

```ts
/** 結果卡上的題目（題目卷整理出來的，考生本來就看得到） */
export type ResultPrompt =
  | { kind: "form"; heading: string | null; label: string | null; parts: PaperPart[] }
  | { kind: "choice"; stem: string; options: ChoiceOption[] }
  | { kind: "matching"; text: string; options: ChoiceOption[] };

export type QuestionResultView = … & {
  expected: string | null;
  /** 題目卷找不到（題組刪了、格式不認得）是 null */
  prompt: ResultPrompt | null;
  /** 完整考卷：在 Section 幾；2.x 是 null */
  section: number | null;
};
```

配對的 `options` 照樣整份帶著，畫面用來把字母換成選項內容（不畫成清單）。

### 純函式（`src/application/exam/resultPrompts.ts`）

`resultPromptsOf(paper: JsonObject): Map<string, { prompt: ResultPrompt; section: number | null }>`

- 2.x：`toPaperView(paper)`，每個空格對到它那一列
- 完整考卷：`toFullPaperView(paper)`，逐段逐區塊：form 同 2.x、choice 拿 stem 和 options、matching 拿 item text 和整組 options；`section` 是 `ielts`
- `label`：那一列沒有文字（只有空格）才帶，否則 null（文字裡已經有，例如 `Address:`）

### Use case（`GetAttemptResult`）

已經讀了 `set`，多呼叫 `resultPromptsOf(set.paper)`，每題補上 `prompt`、`section`；`set` 是 null 時都是 null。權限、正解的處理不動。

### 卡片版面

```
┌ ▌ 3  ✗ 答錯 ─────────────────────┐
│   Personal details                 │  ← 分區標題（小字、muted）
│   Town: ＿＿                       │  ← 題目，這一題的空格標亮
│                                    │
│   （單選才有）                      │
│   A  The museum           你的答案 │
│   B  The park                 正解 │
│   C  The station                   │
│                                    │
│   你的答案  Brantwod                │
│   正解      Brantwood（也算對：…）  │  ← 只有 answerKeyVisible
│ ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄ │
│   （#336）逐字稿與依據              │  ← 預留位置
└────────────────────────────────────┘
```

- 你的答案、正解：一行一個 `dl`（手機上標籤在上、內容在下；`sm` 以上並排）。空白寫「（空白）」，muted
- 單選、配對的答案是字母時補上選項內容；字母對不到選項就只寫字母
- 預留區：卡片最下面，用分隔線隔開。#336 在這裡放「逐字稿」（依據那一句的說話者和整句）和「依據」（那句裡標亮的引文）。資料由伺服器決定給不給（`QuestionResultView` 加 `evidence`，沒權限是 null），沒資料就整塊不畫、不留空白

### 給 #336 的接口（這張不做）

- `QuestionResultView.evidence: { speaker: string; text: string; quote: string } | null`
- `GetAttemptResult`：有 `viewAnswerKey` 才讀 `findPrivate`，把逐字稿的依據對到每一題；沒權限不讀、一律 null（資料不出伺服器）
- `ResultCard`：`evidence` 不是 null 才畫預留區

## 任務

- [x] T1：`resultPromptsOf` 純函式與單元測試
  - 影響：`src/application/exam/resultPrompts.ts`、`resultPrompts.test.ts`
  - 驗證：`pnpm test`（2.x 填空列、沒文字的列補 label、完整考卷單選／配對、題號對得上）
  - 對應：AC-1
- [x] T2：`GetAttemptResult` 補 `prompt`、`section`；`QuestionResultView` 加欄位
  - 影響：`src/application/exam/examResult.ts`、`getAttemptResult.ts`、`examFlow.test.ts`、`fullExamFlow.test.ts`
  - 驗證：`pnpm test`（2.x、完整考卷有 prompt；題組刪了是 null；路人仍沒有正解）
  - 對應：AC-1
- [x] T3：`ResultCard` 與 `ExamResult` 改成卡片，完整考卷照 Section 分組
  - 影響：`src/presentation/components/exam/ResultCard.tsx`、`ExamResult.tsx`
  - 驗證：本機開成績頁，手機寬度（375px）看：一欄、不用橫向捲動；學生看得到正解，路人看不到
  - 對應：AC-1、AC-2、AC-3
- [x] T4：翻譯
  - 影響：`messages/zh-TW.json`、`messages/en.json`
  - 驗證：`pnpm test`（messages key 一致）
  - 對應：AC-1
- [x] T5：驗收
  - 影響：—
  - 驗證：`pnpm lint && pnpm test && pnpm build`
  - 對應：—（交付前檢查）

### 產出前對照

- 未被任務負責的 AC：無（AC-3 在 T3 留位置，資料接口寫在「給 #336 的接口」）
- 對不到 AC 的任務：T5（驗收，不對應單一 AC）

## 待釐清

- [ ] 配對題要不要在卡片裡列全部選項：先不列（手機太長），Marsen 看過再決定
