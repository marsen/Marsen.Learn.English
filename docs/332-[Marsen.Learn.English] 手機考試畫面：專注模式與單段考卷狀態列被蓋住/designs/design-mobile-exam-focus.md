# Design: 手機考試畫面：專注模式與單段考卷狀態列被蓋住

**來源**：issue #332 的「重點」與驗收條件（判級 `build`：寫 design、不寫 spec）

| 編號 | 內容 |
| --- | --- |
| AC-1 | 手機考試時進入專注模式：隱藏網站頂列 |
| AC-2 | 頂端只留一行：段號、時間、進度 |
| AC-3 | 換段、還剩幾題沒填移到底部 |
| AC-4 | 單選鈕放大，輸入框不被鍵盤擋住 |
| AC-5 | 修正：單段考卷往下捲時，錄音狀態列被網站頂列蓋住 |
| AC-6 | 同一套元件，靠排版切換，不另做手機專用頁面；電腦版不變 |
| AC-7 | Marsen 用 iPhone 實際考一次完整考卷和單段考卷，流程順暢 |

## 內容

### 什麼時候算「手機」、什麼時候進專注模式

- 手機＝寬度小於 `md`（768px），跟網站其他地方切換側邊欄／手機頂列的界線一樣。不看裝置種類（UA），平板直放也算手機版面。
- 專注模式＝**開始考試後到跳去成績頁**（`ExamRunner` 的 `stage` 不是 `intro`）。考試說明頁（還沒開始）不是；交卷後等跳頁的畫面也維持，頂列才不會閃一下。
- 切換方式：`ExamRunner` 在這段時間把 `<html>` 加上 `data-exam-focus`，離開這段（或元件卸載）就拿掉。`globals.css` 定義 Tailwind 變體 `exam-focus:`（`html[data-exam-focus]` 底下才生效），各元件自己決定專注模式時長怎樣。
  - 為什麼不用路由或 props：網站頂列在 `AppShell`（伺服器端的版面），考試是不是開始了只有瀏覽器端的 `ExamRunner` 知道；用一個 `<html>` 屬性＋CSS 就不用把狀態往上傳，也不用改版面結構。
  - 電腦版不受影響：所有專注模式的樣式都加 `max-md:` 或寫在 `md:hidden` 的元素上。

### 隱藏網站頂列（AC-1）

- 登入後的手機頂列（`AppSidebar` 裡 `md:hidden` 那條，z-30）：專注模式 `hidden`。
- 路人的頂列（`GuestBar`）：專注模式且手機時 `hidden`；電腦照舊顯示。
- 結果：考試中手機上沒有選單、語言切換、登出。考試本來就有離開提醒，選單拿掉剛好少一個誤觸離開的入口；要換語言在開始前換。

### 頂端一行（AC-2）

完整考卷和單段考卷共用同一條黏在頂端的狀態列（`data-exam-top`），裡面分兩種排法：

- **手機**（`md:hidden`）：一行 `♪S3｜看題 第 1–5 題｜0:25｜12:34 / 30:00`，底下貼一條細的錄音進度條（不另佔一行文字）。
  - 段號＝錄音正在播的段（單段考卷沒有段號就不顯示）。
  - 階段文字用短版（翻譯檔 `exam.focus.*`），太長就截斷（`truncate`）；倒數秒數和錄音時間另外放，不會被截掉。
- **電腦**（`hidden md:contents`）：原本的長版狀態文字、進度條、步驟條，排法和順序都不變（`md:contents` 讓它們照舊直接排在 grid 裡）。
- 錯誤訊息照舊顯示在狀態列裡（完整考卷）或底下（單段考卷）。

### 狀態列被蓋住（AC-5）

- 原因：單段考卷的狀態列 `sticky top-0 z-10`，手機頂列 `sticky top-0 z-30`、電腦內容區上方列 `DesktopTopBar` `sticky top-0 z-20`，兩個都會蓋住它（電腦版也會）。
- 修法：
  - 手機：專注模式把頂列拿掉了，狀態列 `top-0` 就是畫面最上面。完整考卷原本的 `top-[61px]`（讓出手機頂列）同樣改成 `top-0`。
  - 電腦：上方列高度跟著版面走：登入後的版面（`AppShell`）在 md 以上設 CSS 變數 `--shell-top`＝h-14（`DesktopTopBar`），狀態列用 `md:top-(--shell-top,0px)`。路人的上方列不黏頂，沒設變數就是 0，不會空一條。單段、完整考卷都這樣（完整考卷原本寫死 `md:top-14`，路人用電腦考時上面空 56px，一起修掉）。

### 底部（AC-3）

手機才有一條固定在底部的列（`fixed bottom-0`，`md:hidden`，有 iPhone 底部安全區的留白），內容區底部留空間不被它擋住：

- **完整考卷**：`‹ S1`｜`S2・還剩 3 題沒填 ▴`｜`S3 ›`（最後一段的下一頁是 `交卷 ›`）。
  - 中間點開往上展開各段清單（就是原本步驟條的手機版：每段剩幾題、♪ 錄音在哪段、交卷頁），點了就換頁並收起。
  - 原本黏在頂端的手機版步驟條（`details`）搬到這裡；頂端不再有。
  - 原本在內容下面的「上一段／下一段」按鈕只在電腦顯示（`hidden md:flex`）。
- **單段考卷**：`還剩 3 題沒填`｜`交卷`。原本內容下面的交卷按鈕只在電腦顯示。交卷照舊先 `confirm`。
- 打字時（填空的輸入框或下拉選單有焦點）底部列先藏起來，不跟鍵盤搶空間（`group-has-[…:focus]`）。

### 單選鈕和輸入框（AC-4）

- 單選鈕：手機上放大成 20px，整個選項列上下多留空間，點字也算點到（本來就是 `label`）。電腦不變。
- 輸入框不被擋住：填空輸入框 `onFocus` 時（只在手機寬度），等鍵盤升起（約 350ms）後檢查輸入框是不是落在「頂端狀態列下緣」到「鍵盤上緣（`visualViewport`）」之間，不在就捲到中間附近。
  - 算要不要捲、捲多少是純函式 `scrollDelta`（`src/presentation/lib/keepInView.ts`），有單元測試；接 DOM 的部分很薄。
  - iOS 自己也會把輸入框捲進畫面，但它不知道頂端狀態列，常常剛好被狀態列蓋住；這裡補上。
- 字級維持 16px（瀏覽器預設），iPhone 點輸入框不會自動放大頁面。

### 實作時多修的：手機版面被撐寬

做的時候發現，手機上開始考試後整頁被撐寬到 446px（iPhone 13 寬 390px），畫面會縮小、可以左右滑。原因是填空題的「題號＋輸入框」用 `whitespace-nowrap` 包住，後面的空格也包在裡面，同一行兩格填空（例如 Address 的 2、3 題）之間就沒有地方能換行。改成把空格放在 `nowrap` 外面（`ExamPaper.tsx`），電腦上看起來一樣。

### 不做

- 不另做手機專用頁面或元件：同一個 `ExamRunner`／`ExamSteps`／`ExamPaper`，只靠 `md:`、`max-md:`、`exam-focus:` 排版切換。
- 不在考試中提供語言切換（手機）。
- 審稿頁（`ReviewForm`）不在這次範圍。

## 任務

- [x] T1：專注模式開關：`ExamRunner` 在 `running`/`submitting` 時給 `<html>` 加 `data-exam-focus`；`globals.css` 加 `exam-focus` 變體
  - 影響：`ExamRunner.tsx`、`globals.css`
  - 驗證：開始考試後 `<html>` 有 `data-exam-focus`，交卷跳頁前、離開元件時拿掉（瀏覽器 devtools 看）
  - 對應：AC-1、AC-6
- [x] T2：專注模式時藏起手機頂列與路人頂列
  - 影響：`AppSidebar.tsx`、`GuestBar.tsx`
  - 驗證：手機寬度開始考試，頂列消失；電腦寬度上方列照舊
  - 對應：AC-1、AC-6
- [x] T3：頂端狀態列：手機一行（段號、階段、倒數、錄音時間＋細進度條），電腦照舊；新增翻譯 `exam.focus.*`（中英 key 一致）
  - 影響：`ExamRunner.tsx`、`messages/*.json`
  - 驗證：390px 寬度狀態列只有一行；`pnpm test`（翻譯 key 一致）
  - 對應：AC-2、AC-6
- [x] T4：狀態列黏的位置：手機 `top-0`、電腦 `md:top-(--shell-top,0px)`（AppShell 設變數；單段、完整考卷都是）
  - 影響：`ExamRunner.tsx`、`AppShell.tsx`
  - 驗證：單段考卷往下捲，手機、電腦的狀態列都在最上面、不被蓋住
  - 對應：AC-5
- [x] T5：手機底部列：完整考卷換段＋未填題數（點開各段清單），單段考卷未填題數＋交卷；打字時藏起來；電腦的翻頁、交卷按鈕照舊
  - 影響：`ExamRunner.tsx`、`ExamSteps.tsx`
  - 驗證：390px 寬度底部列出現、換段正確、點開清單可跳段；電腦寬度和改前一樣
  - 對應：AC-3、AC-6
- [x] T6：單選鈕放大；填空輸入框聚焦時捲到頂端狀態列和鍵盤之間（`keepInView`，純函式附測試）
  - 影響：`FullExamPaper.tsx`、`ExamPaper.tsx`、`src/presentation/lib/keepInView.ts`(+test)
  - 驗證：`pnpm test`；iPhone 點最下面的填空題，輸入框在鍵盤上方、不被狀態列蓋住
  - 對應：AC-4
- [x] T6b：填空題的空格移到 `nowrap` 外面，手機版面不被撐寬
  - 影響：`ExamPaper.tsx`
  - 驗證：390px 寬開始考試，`document.documentElement.scrollWidth` 是 390（改前 446）
  - 對應：AC-6、AC-7
- [x] T7：驗收：`pnpm lint && pnpm test && pnpm build`；PR 寫 iPhone 連 worktree dev server 的方法
  - 影響：—
  - 驗證：指令全過
  - 對應：AC-7（實考由 Marsen 做）

### 產出前對照

- 未被任務負責的 AC：無（AC-7 的 iPhone 實考由 Marsen 做，T7 提供連線方式）
- 對不到 AC 的任務：無

## 待釐清

- [ ] iPhone 鍵盤升起時 `visualViewport` 的行為各版本不同，`keepInView` 的效果要靠 Marsen 實考確認；不順再調延遲或改用 `scrollIntoView`
