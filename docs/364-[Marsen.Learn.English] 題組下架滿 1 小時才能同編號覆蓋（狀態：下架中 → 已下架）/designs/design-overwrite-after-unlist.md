# Design: 題組下架滿 1 小時才能同編號覆蓋

**來源**：marsen/Marsen.Backlog#364 的驗收條件（判級 `build`，不寫 spec）

| AC | 內容 |
|---|---|
| AC-1 | 下架時記下架時間；未滿 1 小時「下架中」、滿 1 小時「已下架」（domain 純函式、有測試） |
| AC-2 | 題組清單在下架的題組旁顯示「下架中／已下架」和 ⓘ |
| AC-3 | 同編號上傳：上架中、下架中擋下並顯示原因；已下架就覆蓋；已刪除照 #345 擋下 |
| AC-4 | 覆蓋前開始的作答不配新題目卷、逐字稿；還沒交卷的作答不被新答案卡批改 |
| AC-5 | 確認下架後沒有路徑能開始考 |
| AC-6 | migration 只加可空欄位、舊版程式照常運作；文件更新 |

## 內容

### 狀態（domain，`src/domain/examSet/listing.ts`）

- 新欄位 `exam_sets.unlisted_at`（timestamptz，可空；migration `0017`）。`ExamSet.unlistedAt: Date | null`
- `listingStateOf(set, now)`：
  - `access` 是 `public`／`members` → `listed`（上架）
  - `unlisted` 且 `unlistedAt` 有值、`now - unlistedAt < 1 小時` → `unlisting`（下架中）
  - 其他（`unlisted` 且滿 1 小時，或 `unlistedAt` 是 null）→ `unlisted`（已下架）
- 1 小時寫死成常數 `UNLISTING_MS`（Marsen 定案，不照錄音長度算）
- `minutesUntilOverwritable(set, now)`：下架中還要幾分鐘（無條件進位），其他是 null
- `unlistedAtAfter(current, nextAccess, now)`：設開放對象時的新下架時間
  - 改成上架／公開 → null
  - 本來就下架 → 保留原本的（重送一次下架不重算）
  - 從上架改成下架 → now
- `overwriteBlockOf(set, now)`：`setDeleted`／`setListed`／`setUnlisting`／null（可以覆蓋）

### `unlisted_at` 是 null 的意思（決定）

null＝「沒有記到下架時間」：新上傳（一上傳就是下架，從沒開放過）、#364 之前就下架的。一律當「已下架」，可以覆蓋。

- 新上傳的不記下架時間：上傳完沒人考得到，傳錯了可以馬上再覆蓋，不用等 1 小時
- 不回填既有資料：#364 之前剛下架的，靠下面「覆蓋前檢查作答」擋住還在考的人
- 覆蓋後 `unlisted_at` 保留覆蓋前的值（還是已下架），一樣可以馬上再覆蓋：覆蓋後是下架，沒人能開始考

### 下架後能不能開始考（AC-5 調查結果）

建立作答只有一條路：`StartExam`（`attempts.create` 全站只有這裡呼叫），用 `findById`（排除已刪除）＋ `canTake`，`canTake` 對 `unlisted` 一律回 false，不分角色。

- 老師審稿：只聽審稿錄音（`GetExamSetAudio`），不建立作答
- 工作室（`/admin/sets/<編號>/edit`）：改的是出題資料夾，不建立作答
- 首頁試考：`findPublic` 只找 `public`
- 續考（`OpenExam.resumable`）：只讓「已經開始」的作答續交，不建立新的

結論：下架後沒有路徑能開始新的考試。剩下兩個縫，用「覆蓋前檢查作答」補：

1. 開始考試的檢查和建立之間剛好被下架（毫秒級）
2. `unlisted_at` 是 null 的舊資料、或回滾到舊版程式時 `unlisted_at` 沒更新

### 覆蓋流程（application，`UploadExamSet`）

1. 驗證 set.json、錄音（照舊）
2. 編號沒用過 → 新增（照舊）
3. 用過且已刪除 → `setIdTaken`（#345 規則不變，見下面決定）
4. `overwriteBlockOf` 不是 null → `setListed`／`setUnlisting`（後者帶還要幾分鐘）
5. 這套題還沒交卷的作答（新 port `AttemptRepository.listUnsubmittedBySet`）：
   - 已過期限的 → 先用**舊的**答案卡結算成白卷（跟 `SettleOverdueAttempts` 同一個 `handIn`）。不然覆蓋後才被結算，會用新答案卡、新題數批改
   - 還在期限內的 → 擋下 `setInUse`（有人還在考）
6. 錄音雜湊不同才另存新檔（舊檔留著）
7. `sets.replace`：題組、私密部分整套換掉；狀態待審、下架；目前的審稿意見清掉（審稿紀錄保留）；`uploadedAt` 換成現在。
   SQL 加條件「還是下架、`unlisted_at` 跟檢查時一樣、沒有刪除」，條件不符（檢查後剛好被上架、又下架）回 false → 回 `setListed`，不寫入

覆蓋後待審、下架（跟 #345 之前一樣）：題目換了，老師要重審，管理員再上架。

### 覆蓋前開始的作答（AC-4）

沿用 `setReplacedSince`：作答開始時間比題組上傳時間早，成績卡不配題目卷、逐字稿；分數、每題對錯交卷時就存好了，照舊。覆蓋會把 `uploadedAt` 換成現在，所以舊作答自然不配。

### 已刪除的題組（決定：照 #345 擋下）

刪除是「這套題不要了」的動作，已刪除的清單唯讀、不能復原。開放覆蓋等於變相復原，還要決定覆蓋後刪除標記怎麼辦；目前的需求（重組錄音的三份）都是下架、沒刪除。沒有強理由，維持擋下，訊息改成只講已刪除。

### 畫面（AC-2、AC-3）

- `ListExamSets` 每一列多帶 `listing`（狀態）、`overwriteInMinutes`（下架中還要幾分鐘），在伺服器算好傳給清單（不在瀏覽器算現在時間，避免前後不一致）
- 題組清單「開放對象」欄：下架的那列，開關後面加「下架中／已下架」和 `InfoTip`
- 上傳頁：失敗原因用翻譯檔 `errors.upload.setListed`／`setUnlisting`／`setInUse`／`setIdTaken`；覆蓋成功那一行標「已覆蓋（待老師審稿）」
- 管理員專用，不做手機版；只加一段文字和 ⓘ，不動版面

### 設開放對象（`SetExamAccess`）

讀目前的題組（`findById`），用 `unlistedAtAfter` 算新的下架時間，`sets.setAccess(setId, access, unlistedAt)` 一起寫。

### migration（AC-6）

`0017`：`ALTER TABLE exam_sets ADD COLUMN unlisted_at timestamptz;`。只加可空欄位，舊版程式不讀不寫，照常運作。

## 任務

- [x] T1：domain `listing.ts`＋測試（狀態、還要幾分鐘、設開放對象後的下架時間、能不能覆蓋）
  - 影響：`src/domain/examSet/listing.ts`、`examSet.ts`
  - 驗證：`pnpm test src/domain/examSet/listing.test.ts`
  - 對應：AC-1、AC-3
- [x] T2：schema、migration `0017`、drizzle／記憶體 repository（`unlistedAt`、`setAccess` 帶下架時間、`replace`、`listUnsubmittedBySet`）
  - 影響：`src/infrastructure/db/schema.ts`、`drizzle/`、`src/infrastructure/persistence/*`、`examSetRepository.ts`、`attemptRepository.ts`
  - 驗證：`pnpm build`（型別）、application 測試
  - 對應：AC-1、AC-6
- [x] T3：`SetExamAccess` 記下架時間＋測試
  - 影響：`src/application/examSet/setExamAccess.ts`
  - 驗證：`setExamAccess.test.ts`
  - 對應：AC-1
- [x] T4：`UploadExamSet` 覆蓋流程＋測試（上架、下架中、已下架、已刪除、還在考、過期未交先用舊答案卡結算、舊作答不配新題目卷）
  - 影響：`src/application/examSet/uploadExamSet.ts`、`examSetResult.ts`、`copyModel.test.ts`、`uploadExamSet.test.ts`、DI
  - 驗證：`pnpm test`
  - 對應：AC-3、AC-4、AC-5
- [x] T5：`ListExamSets` 帶狀態＋清單畫面（下架中／已下架＋ⓘ）、上傳頁訊息（已覆蓋、錯誤代碼）、翻譯檔
  - 影響：`listExamSets.ts`、`ExamSetTable.tsx`、`BatchUploadForm.tsx`、`formStates`、`app/actions/examSet.ts`、`messages/*.json`
  - 驗證：`pnpm test`（翻譯 key 一致）、`pnpm build`、3100 目視
  - 對應：AC-2、AC-3
- [x] T6：文件 `docs/set-overwrite.md`、`generator/README.md`
  - 影響：兩份文件
  - 驗證：目視
  - 對應：AC-6

### 產出前對照
- 未被任務負責的 AC：無（AC-5 是調查，結論寫在本文件，覆蓋前檢查作答由 T4 負責）
- 對不到 AC 的任務：無

## 待釐清
- （無；決定都記在上面）

## 驗收時的調整（2026-12-11，Marsen 同意）

- proxy（#360）的上傳上限跟 Server Action 共用 `UPLOAD_BODY_LIMIT`，完整考卷不被截斷（6540986）
- 等待時間參數化：環境變數 `SET_UNLIST_WAIT_SECONDS`（秒，必填，正式 3600、本機可設幾秒），由 DI 傳進 `UploadExamSet`、`ListExamSets`，domain 函式收 `waitMs`
- 題組清單：不標「下架中／已下架」；「下架」按鈕一直帶 ⓘ（按鈕裡、文字後面），說明下架後要等一段時間才能覆蓋，不寫剩幾分鐘（上傳被擋時才寫）。`ListExamSets` 因此不再帶上下架狀態
- 下架中的火藥線（Marsen 提議）：「下架」按鈕外框下架中是靛藍底、燃燒端有藍綠色同心圓漣漪往外擴散（新 token `info`、`info-glow`、`fire`、`fire-core`；樣式 `fuse-wave`、`fuse-ripple`、`fuse-spark`），灰色從右往左吃掉、燃燒端藍綠色火光閃爍；每次下架用下架時間當 key 重新掛上，上架再下架也會從頭燒，總長 `SET_UNLIST_WAIT_SECONDS`，從伺服器算的已經過時間接著燒（`ListExamSets` 帶 `unlisting: { elapsedMs, waitMs }`，domain `unlistingProgressOf`）；燒完文字從「下架中」換回「下架」。沒記到下架時間的不燒
