# Design: 副本模型——開始考了就一定考得完

**來源**：[#345](https://github.com/marsen/Marsen.Backlog/issues/345)（判級 `build`：不寫 spec，用 issue 重點當驗收條件；`/flow:review` 加做資安檢查）

行號以 `main`（1c789b6，已合併 #44–#50）為準。待釐清 D1–D6 已和 Marsen 逐點定案（2026-12-10）。

| AC | 內容（取自 issue 重點） |
|---|---|
| AC-1 | 開始考試後，母本**下架**不影響考完、交卷、看成績 |
| AC-2 | 開始考試後，母本**刪除**不影響考完、交卷、看成績 |
| AC-3 | 刪題組改成刪除標記：從清單消失、不能再開始考；已開始的作答照樣讀得到題目、答案卡、錄音 |
| AC-4 | 考試中（錄音、交卷）不再回頭檢查母本現在能不能考 |
| AC-5 | 真正清掉（資料列＋錄音檔）不在本 PBI，併 #342 |

---

## 內容

### 1. 現況盤點（main）

**讀母本的地方（以 attempt.setId 去查目前的題組）**

| 位置 | 讀什麼 | 母本變動時 |
|---|---|---|
| `src/application/examSet/getExamSetAudio.ts:41-44` | `findById` ＋ `canTake`（非審稿者） | **下架**：`canTake` 為 false → 404，考到一半錄音斷（播放器出錯重拿網址時 `ExamRunner.tsx:274` 也拿不到）。**刪除**：找不到 → 404 |
| `src/app/exam/[setId]/audio/route.ts` | 呼叫上面的 use case，只帶 setId，**不知道是哪次作答** | 同上 |
| `src/app/admin/sets/[setId]/audio/route.ts` | 也用同一個 `GetExamSetAudio`（審稿路由考生也拿得到） | — |
| `src/application/exam/handIn.ts:30-34` | `findById` ＋ `findPrivate`，缺一回 `null` | **刪除**：`SubmitExam` 回 `not_found`，作答永遠懸著。**覆蓋**：用新答案卡批改舊作答 |
| `src/application/exam/settleOverdueAttempts.ts:28` | `findById` 取錄音長度算期限 | **刪除**：跳過不結算，作答永遠懸著 |
| `src/application/exam/settleAttemptOnView.ts:36`（#344） | `findById` 取錄音長度 | **刪除**：不結算 |
| `src/application/exam/getAttemptResult.ts:31-42` | 題目卷、`fullExamGradeOf`、逐字稿依據（#336） | **刪除**：只剩分數、對錯，沒題目、依據、級分；標題變 set_id。**覆蓋**：`setReplacedSince`（`domain/exam/attempt.ts:79`）擋掉題目、依據 |
| `src/application/exam/listMyAttempts.ts:26` | `list()` 取標題、級分 | **刪除**：標題變 set_id、沒有級分 |
| `src/application/dashboard/studentDashboard.ts:96,163` | `list()` 取標題、級分；`findPrivate` 取陷阱類型 | **刪除**：標題、級分不見 |
| `src/application/exam/openExam.ts:20-31`、`src/app/exam/[setId]/page.tsx:26` | `canTake` 決定要不要渲染 `ExamRunner` | **下架／刪除**：學生重新整理（或從成績頁被帶回續交，#344）就是錯誤頁，`ExamRunner` 的暫存續交**根本不會跑** |

**刪除／下架／覆蓋時動到什麼**

- 刪除：`DeleteExamSets` → `repo.delete`（`drizzleExamSetRepository.ts:258`，真刪 `exam_sets`，privates／reviews cascade）＋ `storage.delete(audioKey)` 刪錄音
- 下架：`setAccess(…, "unlisted")` 只改欄位；壞在錄音（`canTake`）和考試頁
- 覆蓋：`UploadExamSet`（`uploadExamSet.ts:109-127`）→ `repo.replace` 同一個 PK 整套換掉，新版 `unlisted` → 正在考的人錄音 404、交卷用新答案批改
- `exam_attempts.set_id` 已無 FK（`drizzle/0015_drop_attempt_set_fk.sql`），作答本身不會被刪

**作答能活多久**：`examDeadline = startedAt + totalSeconds + 10 分`（`domain/exam/attempt.ts:29`）。過了只能被結算成白卷。這是「錄音授權」的時間上限。

### 2. 方案

| | A. 刪除標記（採用） | B. 開始時存快照 | C. 版本化題組 |
|---|---|---|---|
| 做法 | `exam_sets` 加 `deleted_at`；刪除只標記；作答相關的讀取包含已刪除的 | `exam_attempts` 存當時的 paper／answers／transcript／audioKey | 主鍵改 (set_id, version) |
| 解刪除／下架 | 是 | 是 | 是 |
| 解覆蓋 | 否 → **D1 拿掉覆蓋** | 是 | 是 |
| migration | 加一個可空欄位 | 加欄位＋舊作答兩套讀法 | 改主鍵、所有 FK，分兩次上線 |
| 改動面 | 小 | 中 | 大 |

採用 A ＋ 拿掉覆蓋上傳（D1、D2）。改版＝出題工具給新編號上傳，舊的由管理員刪除；刪除標記自然達成「停收新考生 → 等考完」。之後真要「覆蓋後舊作答仍看得到當時題目」再升級 C，`deleted_at` 不衝突。

### 3. Repository 介面

- `ExamSet.deletedAt: Date | null`；新型別 `DeletedExamSet`（清單用）
- **排除已刪除**（預設安全）：`exists`、`list`、`listSummaries`、`findById`、`findPublic`、`setAccess`（記憶體版）
- **包含已刪除**，只給「作答已經存在」的流程：`findForAttempt(setId)`、`findManyForAttempts(setIds)`（handIn、兩個結算、成績、錄音、考試紀錄、學生總覽、考卷頁續交）
- `findPrivate`：包含已刪除（只有伺服器讀，呼叫端都先拿過題組）
- `idTaken(setId)`：包含已刪除，給上傳擋撞號
- `listDeleted()`：管理員唯讀清單，刪除時間新的在前
- `delete` → `markDeleted(setId, at)`：設 `deleted_at`，同時 `access='unlisted'`（回滾保險，見 §6）
- `replace` 拿掉
- `canTake` 加 `deletedAt` 為空的條件（多一道保險）

### 4. 考試錄音改憑作答（D5）

考試錄音只在按「開始」之後才載入（`ExamRunner.tsx:253`），所以完全改成憑作答拿：

- 網址：`/exam/<setId>/audio?attempt=<attemptId>`（`ExamRunner` 拿到 `sheet.attemptId` 後組網址；不動路由資料夾，避免和 `history`、`result` 靜態段互搶）
- 新 use case `GetAttemptAudio`，全部成立才給，否則 null → 404，不分原因：
  1. 有「考試」權限（只有管理員角色的帳號沒有）
  2. 作答存在，且 `attempt.setId === setId`
  3. `ownsAttempt(attempt, ownerOf(taker))`（帳號 id，或路人的 guestId cookie；跟交卷同一套）
  4. `isInProgress`：還沒交卷、`now ≤ examDeadline`（錄音長度取這次作答那套題，含已刪除）
  5. 原本的次數限制（`AUDIO_URL_LIMIT`）照舊（抽成共用的 `audioSourceOf`）
- 防繞過：作答只能由 `StartExam` 建立，那裡仍檢查 `canTake`（且排除已刪除）。權限只延續到這次作答的期限；別人的 attemptId 因 owner 不符拿不到；作答 id 是隨機 UUID
- `GetExamSetAudio` 只留給審稿路由：拿掉 `canTake` 分支，只允許 `reviewSets`，`findById` 排除已刪除。不收緊的話，考試錄音改憑作答後它會變成繞過的後門

### 5. 考試頁續交（T7）

`OpenExam` 加一條：不能開始（不能考、路人非公開），但這個人（帳號或同一個瀏覽器）在這套題有一場 `isInProgress` 的作答 → `{ ok: true, canStart: false }`。

- `ExamRunner` 收 `canStart`：false 時不顯示說明和開始鈕；到瀏覽器上才知道有沒有暫存（伺服器端先不畫），有暫存就走原本的續交（#285），沒有（換了瀏覽器、交不出去）就換成共用錯誤頁內容
- 只看自己的作答；別人的、已交卷、過期的照原本：登入的人錯誤頁、路人去登入
- 順手修：原本 `if (resuming)` 寫在 `if (stage === "intro")` 後面，永遠走不到（續交時畫面顯示的是開始頁），改到前面

### 6. Migration（舊版程式還能用）

- `drizzle/0016_exam_set_deleted_at.sql`：`ALTER TABLE exam_sets ADD COLUMN deleted_at timestamptz;`（可空、無預設）——舊版程式不讀它
- 上線順序：migration 先跑 → 新版上線。中間窗口舊版刪題組是真刪（跟現在一樣）
- **回滾**：新版標記刪除過的題組，回到舊版時會重新出現在管理清單；刪除時同時設 `unlisted`，舊版也不會讓人考。已記在 `docs/deploy-cloud-run.md`
- 不刪欄位、不改主鍵，不需要分兩次上線

### 7. 錯誤處理

- 上傳撞號：商業邏輯回錯誤代碼 `setIdTaken`（文字在 `errors.upload.setIdTaken`），上傳頁那一行顯示失敗
- 錄音拿不到：404，不分原因
- 考試頁不能開也不能續交：`notFound()` 共用錯誤頁（瀏覽器端沒有暫存時用 `ErrorContent`），不透露原因
- 已刪除清單：沒權限 `notFound()`

---

## 任務

- [x] T1：`exam_sets.deleted_at` 欄位與 migration
  - 影響：`src/infrastructure/db/schema.ts`、`drizzle/0016_exam_set_deleted_at.sql`、`drizzle/meta`
  - 驗證：`pnpm db:migrate` 在 dev branch 成功；欄位可空，舊版程式讀寫不受影響
  - 對應：AC-2、AC-3
- [x] T2：domain：`ExamSet.deletedAt`、`DeletedExamSet`、`canTake` 排除已刪除、`isInProgress`
  - 影響：`src/domain/examSet/examSet.ts`、`access.ts`、`src/domain/exam/attempt.ts`（＋測試）
  - 驗證：`pnpm test`（已刪除、期限邊界）
  - 對應：AC-3、AC-4
- [x] T3：Repository：一般查詢排除已刪除；新增 `findForAttempt`、`findManyForAttempts`、`idTaken`、`listDeleted`；`delete` → `markDeleted`；拿掉 `replace`；inMemory 同步
  - 影響：`src/domain/examSet/examSetRepository.ts`、`drizzleExamSetRepository.ts`、`inMemoryExamSetRepository.ts`
  - 驗證：測試：標記後清單不見、`findForAttempt`／`findPrivate` 仍讀得到
  - 對應：AC-2、AC-3
- [x] T4：`DeleteExamSets` 改 `markDeleted`，**不刪錄音檔**（D4）
  - 影響：`src/application/examSet/deleteExamSets.ts`、DI、測試
  - 驗證：刪除後 storage 仍有錄音、題組不在 `list()`
  - 對應：AC-3、AC-5
- [x] T5：作答流程改讀 `findForAttempt`／`findManyForAttempts`：`handIn`、`SettleOverdueAttempts`、`SettleAttemptOnView`、`GetAttemptResult`、`ListMyAttempts`、`studentDashboard`
  - 驗證：測試「開始 → 下架／刪除 → 交卷成功、成績頁有題目、依據、級分」「開始 → 刪除 → 過期 → 結算成白卷」「考試紀錄用原標題」（D3）
  - 對應：AC-1、AC-2、AC-4
- [x] T6：考試錄音改憑作答（D5）：新 `GetAttemptAudio`；考試路由讀 `?attempt=`；`ExamRunner` 組網址；`GetExamSetAudio` 只留審稿
  - 影響：`src/application/exam/getAttemptAudio.ts`（新）、`src/application/examSet/getExamSetAudio.ts`、`src/app/exam/[setId]/audio/route.ts`、`ExamRunner.tsx`、`examSetContainer.ts`
  - 驗證：測試：自己的作答期限內可拿；他人、別的瀏覽器、已交卷、過期、setId 不符、不存在一律 null；下架／刪除後仍可拿；審稿路由考生拿不到、已刪除不給。資安檢查
  - 對應：AC-1、AC-2、AC-4
- [x] T7：考試頁在題組不能開始時，仍讓自己還在考的那一場續交
  - 影響：`src/application/exam/openExam.ts`、`src/app/exam/[setId]/page.tsx`、`ExamRunner.tsx`
  - 驗證：測試 `OpenExam` 的 `canStart`；本機：開始考 → 下架 → 重新整理 → 自動交卷並進成績頁
  - 對應：AC-1、AC-2
- [x] T8：拿掉覆蓋上傳（D1、D2）：同編號（含已刪除）一律回 `setIdTaken`；上傳頁拿掉「已存在／覆蓋」
  - 影響：`uploadExamSet.ts`、`examSetResult.ts`、`app/actions/examSet.ts`、`formStates.ts`、`BatchUploadForm.tsx`、`messages/*.json`、`docs/set-overwrite.md`、`generator/README.md`
  - 驗證：測試「同編號擋下、原本的不動、不存錄音」「已刪除的編號也擋下」
  - 對應：AC-1、AC-2（覆蓋也是母本被換掉）
- [x] T8b：管理員的已刪除清單（D6）：Sets 頁「已刪除的題組」（`/admin/sets?deleted=1`，唯讀）
  - 影響：`ListDeletedExamSets`（`listExamSets.ts`）、`DeletedSetTable.tsx`（新）、`app/admin/sets/page.tsx`、`messages/*.json`
  - 驗證：測試：只給管理員、刪除時間新的在前；本機：刪除後出現在已刪除清單、不在一般清單
  - 對應：D6
- [x] T9：驗收與文件：`pnpm lint && pnpm test && pnpm build`；註解更新；deploy 文件註明回滾
  - 對應：—（收尾）

### 產出前對照

- 未被任務負責的 AC：無（AC-5 由 T4「不刪錄音、不刪資料列」承接，實際清除在 #342）
- 對不到 AC 的任務：T8b（D6，Marsen 定案追加）；T7 的「續交畫面順手修」（原本走不到的分支，續交流程本身是 AC-1／AC-2 需要的）

## 待釐清

- [x] **D1 覆蓋上傳**：拿掉。改版＝新編號上傳新題組，舊的由管理員刪除（刪除標記，不影響正在考與考過的人）
- [x] **D2 編號撞到**：編號就是 id，網站不改編號、不覆蓋；撞到（含已刪除的）一律擋下。避免撞號由 generator 負責（另開 PBI）
- [x] **D3 已刪除題組的成績頁**：照樣顯示題目、依據、級分；考試紀錄用原標題
- [x] **D4 刪除時錄音檔**：本 PBI 不刪，留給 #342
- [x] **D5 審稿路由收緊**：只給審稿者、排除已刪除
- [x] **D6 已刪除的題組**：管理員看得到「已刪除」清單；復原先不做
