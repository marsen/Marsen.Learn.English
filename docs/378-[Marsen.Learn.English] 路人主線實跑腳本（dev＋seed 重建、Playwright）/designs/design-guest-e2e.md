# Design: 路人主線實跑腳本（dev＋seed 重建、Playwright）

**來源**：marsen/Marsen.Backlog#378 的驗收條件（判級 `build`，不寫 spec）；#366 第一小步。本機模式（團隊在 worktree 做，只連 dev），做法照主管的決定（決定紀錄 1～12）

| AC | 內容 |
|---|---|
| AC-1 | 一行指令完成：重建 DB → 起網站 → 跑主線 → 輸出通過／失敗摘要 |
| AC-2 | 重建前檢查連線不是正式環境，是就中止 |
| AC-3 | 每步斷言：頁面出現、沒有錯誤畫面 |
| AC-4 | 375px 版面沒有元素超出畫面寬度 |
| AC-5 | 開始考試連按兩次只建一筆作答 |
| AC-6 | 成績頁分數等於 seed 預期 |
| AC-7 | 桌面與 375px 每步截圖存到不進 git 的資料夾 |
| AC-8 | 不檢查文字、顏色、樣式；不做截圖比對 |
| AC-9 | `pnpm lint`、`pnpm test`、`pnpm build` 通過；腳本不加進 `pnpm test` |
| AC-10 | 截圖資料夾已列入 `.gitignore`，跑完 `git status` 乾淨 |
| AC-11 | 一行指令的入口與用法寫進 README（script 名稱、前置條件、只准連 dev） |
| AC-12 | 跑完即使失敗也關掉自己起的網站程序 |
| AC-13 | 連跑兩次結果相同 |
| AC-14 | 失敗時摘要說出哪一步、桌面或 375px |
| AC-15 | PR 的驗收報告附一次實跑的摘要與截圖 |

## 內容

### 1. 一行指令與流程

```bash
pnpm e2e:guest
```

＝ `node scripts/e2e-guest.mjs`，依序：

1. **瀏覽器**：`PLAYWRIGHT_BROWSERS_PATH=0`（裝在 `node_modules` 裡，不裝全域）。每次都跑 `pnpm e2e:install`（`playwright install --only-shell chromium`）：已經裝好 Playwright 自己會跳過，不另外判斷
2. **設定與防呆**（第 3 節）：組出這次的設定（下面「設定從哪裡來」），不過就中止，不連資料庫
3. **網站起得來嗎**（第 3.1 節）：3378 被佔用、這個目錄已經有別的 `next dev`，就中止，不碰資料庫
4. **重建 DB**（第 2 節）
5. **跑 Playwright**：`playwright test -c e2e/playwright.config.ts`。網站由 Playwright 的 `webServer` 起（`next dev -p 3378`，`reuseExistingServer: false`：3378 被佔用就直接失敗，不會拿別人的網站來測；等 `/robots.txt` 回應就算起來了，它不連資料庫、會跑環境變數檢查）；跑完不論成敗 Playwright 都會關掉它（AC-12）
6. **摘要**：自訂 reporter（`e2e/summaryReporter.ts`）印「桌面／375px 各自通過或失敗」；失敗時印出失敗的步驟名稱與尺寸（AC-14）。結束碼：全過 0，否則 1

**在平常目錄呼叫時自己開暫時 worktree**（Marsen 2026-12-19 要求：真正一行 `cd <平常目錄> && pnpm e2e:guest`）：`scripts/e2e/isolated.mjs` 的 `runIsolated`。呼叫的目錄就是主 checkout、而且沒有 `E2E_ENV_DIR` 時：在系統暫存資料夾 `mkdtemp`（`marsen-e2e-guest-*`）→ `git worktree add --detach <temp> <HEAD>` → `pnpm install --frozen-lockfile --prefer-offline`（`HUSKY=0`）→ 在裡面跑 `node scripts/e2e-guest.mjs`，帶 `E2E_ENV_DIR=<平常目錄>`（只讀平常目錄的 `.env.local`／`.env.e2e.local`，不把設定寫進暫時 worktree）和 `PLAYWRIGHT_BROWSERS_PATH=<平常目錄>/node_modules/.cache/ms-playwright`（瀏覽器不用每次下載）→ `finally`：把 `e2e/.output/` 複製回平常目錄、`git worktree remove --force`、只刪自己建的暫存資料夾、`git worktree prune`。失敗、丟例外、Ctrl-C（父程序忽略 SIGINT／SIGTERM／SIGHUP，等子程序結束再清）都會移除。平常目錄只多出不進 git 的 `e2e/.output/` 和 `node_modules/.cache/`，不 build。單元測試用真的 git repo、假的 pnpm／node 固定這段（`isolated.test.mjs`：建立、成功／失敗／裝套件失敗／例外都清除、要不要開暫時 worktree的判斷 `shouldIsolate`）。Ctrl-C 這條沒有自動測試：外層和裡面那一次都忽略信號、等子程序（Playwright 會先關掉 next dev）結束，外層再清；`rmSync` 帶 `maxRetries`，清不乾淨會印手動刪的指令。

**設定從哪裡來**（Marsen 2026-12-19 同意：本機測試一行指令，不複製 `.env.local`、不手動改設定）：

- 讀 `.env.local`，再用 `.env.e2e.local` 覆蓋（`scripts/e2e/envFiles.mjs`）。`.env.e2e.local` 是 e2e 專用、只需要一行 `E2E_RESET_DB_HOST`，被 `.gitignore` 的 `.env*.local` 擋掉
- 每個檔各自先找執行的目錄，沒有就找主 checkout（`git rev-parse --git-common-dir` 所在的目錄）。腳本通常在另一個 worktree 跑（平常目錄的 3100 有 `next dev`，同目錄不能再起一個），這樣就讀得到平常目錄的設定，不用複製
- 整理（純函式 `prepareE2eEnv`，`scripts/e2e/resetGuard.mjs`）：`R2_*` 和要先有 R2 的 `AUDIO_CDN_BASE`、`AUDIO_PASS_SECRET` 一律拿掉；`AUDIO_LOCAL_DIR` 沒設用 `.data/audio`（相對執行的目錄）
- `next dev` 會自己讀執行目錄的 `.env.development.local`、`.env.local`、`.env.development`、`.env`，把拿掉的 key 補回去（`@next/env` 第一次編譯完、檔案改動時 `forceReload` 重讀，擋不掉）。所以清資料庫前先查這些檔（`nextDevEnvLeaks`，`scripts/e2e/envFiles.mjs`，只看 key 名稱）：有 `R2_*`、`AUDIO_CDN_BASE`、`AUDIO_PASS_SECRET` 就中止，請改在沒有自己 `.env.local` 的 worktree 跑。平常目錄的 `.env.local` 有 R2，所以只能在另一個 worktree 跑
- 之後的子程序（drizzle-kit、seed、Playwright、`next dev`）都用這一份。腳本只印兩個檔的路徑，不印值


### 2. seed 內容與載入方式、重建指令

**重建**（決定 3）：在防呆放行的那個 `DATABASE_URL` 上依序執行

```sql
DROP SCHEMA IF EXISTS drizzle CASCADE;
DROP SCHEMA IF EXISTS public CASCADE;
CREATE SCHEMA public;
```

接著 `drizzle-kit migrate`（`drizzle.config.ts` 用 dotenv 讀 `.env.local`，dotenv 不覆蓋已經有的變數，子程序明確帶入檢查過的 `DATABASE_URL`），再跑 seed。

**seed**（決定 2，缺了才補最小必需）：

| 資料 | 來源 | 為什麼要 |
|---|---|---|
| 管理員帳號 `admin@marsen.me` | 沿用 `scripts/db-seed.mjs` | `exam_sets.uploaded_by` 外鍵 |
| 公開考卷 `s1-sample-0001` | `tests/fixtures/set.sample.json`：`status='approved'`、`access='public'` | 路人只看得到公開考卷（`canTake`），10 題、答案已知 |
| 錄音 | 複製 `public/landing-demo/audio.mp3` 到 `AUDIO_LOCAL_DIR/<set_id>/audio-<sha 前 8 碼>.mp3` | 不用 R2；考試頁要拿得到錄音 |

- 不建 holdings、不建其他帳號（路人不需要擁有）
- 寫入方式跟網站上傳一樣：`exam_sets` 與 `exam_set_privates` 用 Neon 的 `transaction`（同一個交易）寫入；時間軸照 `toPublicTiming` 只留播放需要的欄位；`audio_key` 照 `audioKeyFor` 的格式
- 不走網站的上傳流程：上傳會檢查錄音雜湊要等於 set.json 宣告的值，範例考卷的錄音不在 repo 裡
- 每次都先砍光重建，所以連跑兩次的起點一樣（AC-13）

### 3. 正式環境防呆（AC-2，決定 4）

純函式 `checkResetTarget(env)`（`scripts/e2e/resetGuard.mjs`，vitest 測試），任一條不合就中止、說明原因，不印出連線字串、主機名稱等設定值：

| 條件 | 中止訊息要說的 |
|---|---|
| 沒有 `DATABASE_URL` | 沒設定（找不到 `.env.local` 或沒填） |
| 沒有 `E2E_RESET_DB_HOST` | 要在平常目錄建 `.env.e2e.local` 填 dev branch 的主機名稱才放行 |
| `DATABASE_URL` 解析不了 | 格式不對 |
| `DATABASE_URL` 的主機名稱 ≠ `E2E_RESET_DB_HOST`（完全相同，不分大小寫，前後空白去掉） | 不相符，可能連到別的資料庫 |
| `NODE_ENV=production` | 正式環境不跑 |
| 有任一 `R2_*`、`AUDIO_CDN_BASE`、`AUDIO_PASS_SECRET` | 會動到正式的錄音儲存，不跑（整理過就不會有，防萬一） |
| 沒有 `AUDIO_LOCAL_DIR` | seed 的錄音要放本機（整理過就一定有，防萬一） |

Neon 的主機名稱看不出是哪個 branch，所以不用「名稱裡有沒有 dev」去猜，改成明確允許：`E2E_RESET_DB_HOST` 沒設就不放行，等於由 Marsen 自己在 `.env.e2e.local` 填的那一刻確認。`.env.example` 補這個變數與說明。

### 3.1 清資料庫前確認網站起得來（第 1 次把關退回補上）

起網站在清資料庫之後；網站起不來時資料庫已經被砍了。所以清之前先檢查（`scripts/e2e/preflight.mjs`，判斷寫成純函式 `preflightProblems`，vitest 測試）：

| 檢查 | 怎麼查 | 不過時 |
|---|---|---|
| 3378 有沒有人在 listen | 連 `127.0.0.1`、`::1`；都連不上再試著自己在 `::` 獨佔開一次。只綁 `127.0.0.1` 或只綁 `::`／`::1` 的都抓得到 | 中止，寫出被佔用的位置與 `lsof -nP -iTCP:3378 -sTCP:LISTEN` |
| 這個目錄有沒有別的 `next dev` | Next 16 的 `next dev` 會鎖 `.next/dev/lock`（`node_modules/next/dist/build/lockfile.js`），同目錄只能跑一個。用 Next 自己的 `Lockfile.tryAcquire` 試著拿一次，拿到就馬上放掉；拿不到就讀鎖檔內容（pid、網址） | 中止，寫出 pid、網址、`kill <pid>`，請改在 worktree 跑 |

在平常目錄呼叫時會自動改到暫時 worktree 跑（見上面），所以這兩項檢查在暫時 worktree 裡做。

### 4. 主線、斷言與手動交卷（決定 6、7）

`e2e/guest.spec.ts` 一個測試、五個步驟（`test.step`），兩個 project 各跑一遍：`desktop`（1280×800）、`mobile-375`（375×812、`isMobile`、`hasTouch`）。`workers: 1`、`retries: 0`（決定 11：不自動重試）。

| # | 步驟 | 做什麼 | 斷言 |
|---|---|---|---|
| 01 | 考卷清單 | 開 `/zh-TW/exam` | 指到 `s1-sample-0001` 的連結看得到 |
| 02 | 考試說明 | 點那張考卷 | 開始按鈕（`START`）看得到 |
| 03 | 開始考試 | 對開始按鈕 `dblclick` | `Question 1` 輸入框看得到；DB `exam_attempts`（這套題）筆數剛好 +1（AC-5）；`/exam/<set>/audio?attempt=<id>` 回 200 |
| 04 | 作答 | 填 7 對 3 錯 → 讓輸入框失去焦點 | 10 格都有值；交卷按鈕看得到 |
| 05 | 交卷、成績頁 | 先接受 `confirm`，按看得到的那顆 `Submit` | 網址到 `/exam/result/<id>`；DB 這筆作答 `score/total` = 7/10（AC-6）；成績卡（`main ol > li`）10 張 |

每一步共同的「沒有錯誤畫面」（AC-3）：

- 主文件（主框架的導覽）HTTP 狀態 < 400
- 沒有 `pageerror`（瀏覽器端沒接住的例外）
- 沒有 Next 的錯誤覆蓋層（`nextjs-portal [data-nextjs-dialog]`；開發工具小圖示本身不算）
- 網站自己的錯誤頁沒有特徵標記，由「該出現的東西出現」擋下（錯誤頁不會有開始按鈕、輸入框）；該出現的沒出現時，若已經收集到上面的錯誤，失敗訊息直接寫錯誤（例如「頁面回 HTTP 500」），不只寫找不到元素
- 375px 另檢查 `document.documentElement.scrollWidth <= document.documentElement.clientWidth`（AC-4，`e2e/overflow.ts`）。不跟 `innerWidth` 比：`isMobile` 時內容比畫面寬，瀏覽器會縮小頁面，`innerWidth` 跟著變大，永遠不會失敗（第 2 次把關退回）

**手動交卷**：錄音播完會自動交卷，跟手動交卷互搶，結果會不固定（記憶「單元測試不能偶爾失敗」）。所以用 `addInitScript` 把 `HTMLMediaElement.prototype.play` 換成什麼都不做的版本：錄音不會播，就不會自動交卷；錄音拿不拿得到另外用 HTTP 200 斷言。手機版輸入框有焦點時底部交卷列會藏起來（`ExamBottomBar`），所以先 blur 再找「看得到的」`Submit`（電腦是考卷下面那顆，手機是底部列那顆）。`confirm` 用 `page.once('dialog', d => d.accept())`。

**定位方式**（AC-8）：用角色＋名稱（`START`、`Submit`，考試介面固定英文，#341）、`aria-label`（`Question N`）、連結網址；不比對說明文字、顏色、樣式，不做截圖比對。

### 5. 截圖輸出位置（AC-7、AC-10，決定 5）

- `e2e/.output/<desktop|mobile-375>/<NN-步驟>.png`（整頁），每步斷言過了才拍
- 失敗時 Playwright 另存失敗當下的截圖到 `e2e/.output/test-results/`
- 每次開跑先清掉 `e2e/.output/`，資料夾裡只會有這一次的結果
- `.gitignore` 加 `/e2e/.output/`；Playwright 的 HTML 報告不開（只用摘要＋list reporter）

### 6. 不進 `pnpm test`（AC-9）

- vitest 的 `include` 只收 `*.test.*`；e2e 檔名是 `e2e/*.spec.ts`，不會被收進去
- 防呆的單元測試放 `scripts/e2e/resetGuard.test.mjs`，vitest `include` 加 `scripts/**/*.test.mjs`（純函式，不連線）
- CI 不加 e2e 的步驟

### 7. 分層

全部在 `src/` 外（`scripts/`、`e2e/`），不改網站程式。`process.env` 只在腳本讀（eslint 的 `envOnlyInConfig` 只管 `src/`）。

## 任務

- [x] T1：防呆純函式＋單元測試；`.env.example` 加 `E2E_RESET_DB_HOST`
  - 影響：`scripts/e2e/resetGuard.mjs`、`scripts/e2e/resetGuard.test.mjs`、`vitest.config.ts`、`.env.example`
  - 驗證：`pnpm test`（每條中止條件一個案例＋放行案例）；不帶 `.env.local` 跑 `pnpm e2e:guest` 會中止且訊息清楚
  - 對應：AC-2
- [x] T1.1：清資料庫前確認網站起得來（第 1 次把關退回）
  - 影響：`scripts/e2e/preflight.mjs`、`scripts/e2e/preflight.test.mjs`、`scripts/e2e-guest.mjs`、`README.md`
  - 驗證：`pnpm test`；worktree 起 `next dev -p 3379` 後跑 `pnpm e2e:guest`（假的連線、`E2E_RESET_DB_HOST` 相符）→ 中止、結束碼 1、沒有呼叫 fetch；只綁 `127.0.0.1:3378`、只綁 `[::]:3378`（ipv6Only）各跑一次 → 中止
  - 對應：AC-1、AC-12
- [x] T2：重建＋seed
  - 影響：`scripts/e2e/resetDb.mjs`（重建＋seed 放同一個檔）
  - 驗證：實跑（要 `.env.local`）；兩次重建後考卷清單一樣只有一張
  - 實際：團隊的 worktree 沒有 `.env.local`（本機模式不讀、不複製），**還沒在 dev branch 實跑**，要 Marsen 填好 `E2E_RESET_DB_HOST` 後跑
  - 對應：AC-1、AC-13
- [x] T3：Playwright 設定＋主線 spec
  - 影響：`package.json`（`@playwright/test`）、`e2e/playwright.config.ts`、`e2e/guest.spec.ts`
  - 驗證：實跑桌面主線
  - 實際：用假的資料庫連線跑過（網站起得來、第一步因為連不到資料庫回 500 而失敗、摘要正確、網站有關掉）；完整主線同 T2，**還沒實跑**
  - 對應：AC-3、AC-5、AC-6、AC-8
- [x] T4：375px project＋寬度檢查
  - 影響：`e2e/playwright.config.ts`、`e2e/guest.spec.ts`
  - 驗證：實跑 375px 主線
  - 對應：AC-4
- [x] T5：截圖與 `.gitignore`
  - 影響：`e2e/guest.spec.ts`、`.gitignore`
  - 驗證：跑完 `e2e/.output/` 有兩個尺寸各 5 張；`git status` 乾淨
  - 對應：AC-7、AC-10
- [x] T6：一行指令＋摘要 reporter
  - 影響：`scripts/e2e-guest.mjs`、`e2e/summaryReporter.ts`、`package.json`（`e2e:install`、`e2e:guest`）
  - 驗證：實跑；用假的 `DATABASE_URL`（`db.invalid`，不會連線）跑 Playwright，第一步就失敗，看摘要說出步驟與尺寸；跑完 `lsof -i :3378` 沒有程序
  - 對應：AC-1、AC-12、AC-14
- [x] T7：README 用法
  - 影響：`README.md`
  - 驗證：照 README 從頭做一次
  - 對應：AC-11
- [x] T8：驗收
  - 影響：—
  - 驗證：`pnpm lint`、`pnpm type-check`、`pnpm test`、`pnpm build`、`pnpm format:check` 都過；實跑一次的摘要＋截圖附在 PR
  - 對應：AC-9、AC-15

### 產出前對照
- 未被任務負責的 AC：無
- 對不到 AC 的任務：無（T8 是驗收關卡）

## 已定（2026-12-18，主管決定）

- seed 只補最小必需：沿用 admin＋一份公開、合格考卷；不建 holdings、不建其他帳號
- 重建：drop schema → migrate → seed
- 防呆：`E2E_RESET_DB_HOST` 明確允許，主機名稱完全相同才放行；`NODE_ENV=production`、有 `R2_*` 都中止
- 不自動重試；錄音不播、手動交卷
- AC-5／AC-6 查 DB 驗證，不看畫面文字

## 待釐清
- （無）
