# Design: dev 種子資料（pnpm db:seed）

**來源**：marsen/Marsen.Backlog#384（判級 `build`，只寫這一頁 design，不寫 spec）。本機模式（團隊在 worktree 做，只連 dev），做法照主管的決定 1～11。
**公開考卷是完整考卷**（決定 8 完整版；把關第 1 次退回後改）：Test 001 公開，路人主線 spec 改走四段翻頁。範例考卷 `s1-sample-0001` 不再放進種子資料。

## 1. 一行指令

```bash
pnpm db:seed          # = tsx scripts/db-seed.mts
```

清空 dev 資料庫 → migration → 寫入下面這套資料。`pnpm e2e:guest` 重建時呼叫同一支（`scripts/e2e/resetDb.mjs` 用 tsx 跑 `scripts/db-seed.mts`），所以 e2e 跑完 dev 也是這套。

## 2. 挑哪幾份考卷、為什麼

| 第幾份（照標題） | 狀態 | 開放對象 | 為什麼 |
|---|---|---|---|
| 1（Test 001） | 合格 | 公開 | 路人主線 e2e（#378）走完整考卷；路人看得到的只有這一份 |
| 2～6（Test 002～006） | 合格 | 上架（會員） | 學生、老師日常手動測試；學生擁有 2、3 |
| 7（Test 007） | 待審 | 上架（會員） | 老師審稿、待審考卷的畫面 |

- 來源：`<results>/out/exams/*/{set.json,audio.mp3}`（目前 15 份，schema 3、40 題）。**只讀**，不改、不搬、不上傳
- 挑法：照 `title` 排序（同標題再照編號），每份先用跟網站上傳**同一個** `UploadExamSet` 檢查一次（記憶體 repository＋記憶體儲存，dry run），取前 7 份合格的；不合格的印出原因跳過。資料固定 → 連跑兩次結果一樣
- 為什麼 7 份：公開的不在可解鎖池（`pool.ts`：只算上架的，含待審）。7 份 → 池子 6 份（第 2～7 份）；AC-9「擁有 2 份＋註冊送 3 份 = 5 < 6」成立（實際上註冊送是補到 3 份，學生最後擁有 3 份、池子還剩 3 份）
- 寫入：照網站流程重用 use case，不另寫 SQL 版規則——`UploadExamSet` 上傳 → `ReviewExamSet` 每題＋整套都判 OK（合格）→ `SetExamAccess` 公開或上架。全部走上傳檢查，沒有繞過規則直接寫的資料

## 3. 帳號怎麼登入

| 帳號 | 角色 | 擁有 |
|---|---|---|
| `SEED_OWNER_EMAIL`（Marsen 的 email，從設定讀，不進 git） | 管理員＋老師 | 不用擁有（老師考所有上架的，#377） |
| `seed-teacher@example.com` | 老師 | 同上 |
| `seed-student@example.com` | 學生 | Test 002、003（第 2、3 份）（`source=signup`、`signup#1`／`signup#2`，照 `grantRule.ts`） |

- 登入：到 `/login` 輸入 email。**沒設 `RESEND_API_KEY`** 時用 DevMailer，登入碼直接顯示在登入頁（也印在 dev server 終端機 `[dev-mail] 登入碼 → …`）。有設 Resend 時會真的寄信，`example.com` 收不到 → 測假帳號要在沒設 Resend 的環境
- 測試學生第一次看考卷清單時，註冊送會補第 3 份（`signup#3`，從池子隨機），所以學生最後擁有 3 份，池子（6 份）還剩 3 份
- 不再建 `admin@marsen.me`；`uploaded_by` 用 `SEED_OWNER_EMAIL` 的帳號
- 跑完印出各帳號（Marsen 的那一個只寫「SEED_OWNER_EMAIL 設定的 email」，不印值）

## 4. 錄音路徑

- 寫進**主 checkout**（平常目錄）的 `AUDIO_LOCAL_DIR`，沒設用 `.data/audio`；相對路徑以主 checkout（`E2E_ENV_DIR`，或 git common dir 所在的目錄）解析成絕對路徑
- 直接 `new LocalAudioStorage(絕對路徑)`，不走 DI，絕不碰 R2（R2_*、AUDIO_CDN_*、AUDIO_PASS_SECRET 由 #378 的 `prepareE2eEnv` 拿掉）
- 錄音的 key 是 `<編號>/audio-<sha 前 8 碼>.mp3`，同一份每次一樣 → 重跑以 key 覆蓋，不越堆越多（不刪資料夾，免得刪到手動上傳的）
- `pnpm e2e:guest`：錄音也寫到平常目錄（以前在暫時 worktree、跑完跟著刪），3378 的網站帶同一個絕對路徑
- 3100 要播得到：`.env.local` 要拿掉 R2_*／AUDIO_CDN_*、設 `AUDIO_LOCAL_DIR`（由 Marsen 改）

## 5. 防呆順序（AC-5、AC-11）

`src/infrastructure/seed/runSeed.ts`，每一步不過就 exit 1，**還沒連資料庫**：

1. 讀設定：`.env.local` 再用 `.env.e2e.local` 覆蓋（`readEnvFiles`／`prepareE2eEnv`，#378）；`SEED_OWNER_EMAIL` 沒設就中止
2. `checkResetTarget`（#378，判斷條件不改）：`DATABASE_URL` 主機名稱要等於 `E2E_RESET_DB_HOST`、不是 production、沒有 R2
3. 找來源：`<results>/out/exams` 不存在 → 印路徑中止；合格的不夠 7 份 → 印份數、來源路徑、每份跳過的原因中止
4. 才 DROP SCHEMA、`drizzle-kit migrate`、寫入

## 6. 和 e2e 的關係

- 一個入口兩個指令共用：`pnpm db:seed` 直接跑；`pnpm e2e:guest` 的 `resetDatabase` 改成用 tsx 跑同一支（e2e-guest 自己先跑一次防呆，種子程式再跑一次，同一個函式）
- 路人主線改走完整考卷（`e2e/guest.spec.ts`）：
  - 公開考卷的編號跟著出題工具的資料走，不是常數：spec 從資料庫找 `access = 'public'` 的那一份（`SetExamAccess` 保證全站只有一張公開），順便斷言只有一份。原本 `SEED_SET_ID`／`SEED_PUBLIC_SET_ID` 兩個字面常數都拿掉
  - 要填什麼、預期分數：`e2e/guestAnswers.ts` 的純函式 `guestPlan(答案卡, 題目卷)`，用網站的 `parseAnswerKey`、`grade`、`sectionRangesOf` 算；題號 4 的倍數填錯（字母題換 A↔B、填空填 `wrong`），其他填標準答案。單元測試用 `tests/fixtures/exam.sample.json`（40 題 → 30/40），`vitest.config.ts` 加了 `e2e/**/*.test.ts`
  - 選擇器（對照 `FullExamPaper`、`ExamRunner`、`ExamBottomBar`、`ExamSubmitPage` 與 `messages/en.json`）：填空 `getByLabel("Question n")`、配對下拉選單同一個 aria-label（`exam.full.matchingLabel`）用 `selectOption`、單選鈕 `input[type=radio][name=<題目 id>][value=<字母>]`；翻頁電腦用 `navigation "Pages"` 的 `Next: Section n →`／`Next: Submit →`，手機用 `region "Test controls"` 的 `Sn ›`／`Submit ›`；交卷頁（標題 Submit 的 section）按 `Submit` 再按確認框的 `Yes, submit`
  - 成績頁斷言 40 張卡（`main ol > li`）、分數等於 `guestPlan` 算的
  - 團隊不能跑 e2e（會清空 dev）：選擇器只對照元件確認、`playwright test --list` 確認 spec 載入得了（`@/` 別名可用），實跑由 Marsen 做

## 7. 要準備的設定

| 設定 | 放哪 | 必填 | 說明 |
|---|---|---|---|
| `SEED_OWNER_EMAIL` | 平常目錄 `.env.e2e.local` 或 shell | 是 | 管理員＋老師帳號的 email |
| `E2E_RESET_DB_HOST` | 平常目錄 `.env.e2e.local` | 是 | #378 已有；dev branch 的主機名稱 |
| `SEED_QG_RESULTS` | 同上 | 否 | 出題工具 results 資料夾；沒設用平常目錄的 `generator/results` |
| `AUDIO_LOCAL_DIR` | `.env.local` | 否 | 沒設用 `.data/audio`（平常目錄） |

正式環境不跑 `db:seed`（防呆也擋）。建正式環境管理員的指令另開工作項。

## 8. 檔案

- `scripts/db-seed.mts`：入口（讀設定、接真的資料庫）；`scripts/e2e/*.d.mts`：給 TS 用的 .mjs 型別
- `src/infrastructure/seed/`：`seedPlan`（挑考卷，純函式）、`seedConfig`（設定解析）、`seedSource`（讀來源＋dry run）、`seedDatabase`（用 use case 寫入）、`runSeed`（防呆順序）
- 執行 TS：devDependency `tsx`（鎖 4.23.16；已實測支援 tsconfig `paths` 的 `@/`）。入口用 `.mts`：`package.json` 沒有 `"type": "module"`，`.ts` 會被當 CJS、不能 top-level await
- `e2e/guestAnswers.ts`（＋`.test.ts`）：路人主線要填的答案、預期分數
- 測試：`seedPlan`／`seedConfig`／`seedSource`／`runSeed` 單元測試；`seedDatabase.pglite.test.ts` 在 PGlite 跑真 migration＋真 repository（用假的打包檔，不讀 Marsen 的資料夾）。PGlite 的 drizzle 沒有 `batch`，測試裡補一個依序執行的
