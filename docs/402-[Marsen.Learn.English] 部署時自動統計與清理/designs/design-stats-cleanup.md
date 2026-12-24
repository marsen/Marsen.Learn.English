# Design: 部署時自動統計與清理

**來源**：marsen/Marsen.Backlog#402（判級 `build`：不寫 spec，寫這一頁 design）、母卡 #342 的決定（方案乙）。

| AC | 驗收條件 |
|---|---|
| AC-1 | 路人作答只刪沒有帳號、滿 2 年、所屬月份已月結的 |
| AC-2 | 會員的、已認領的、沒滿期的、沒月結月份的，一筆都不刪 |
| AC-3 | 登入碼只刪滿 180 天、所屬月份已月結的 |
| AC-4 | 其他資料表一列都不刪 |
| AC-5 | 連跑兩次、中途失敗後再跑，統計數字不變；兩張表要嘛都寫、要嘛都沒寫；月結失敗就不刪 |
| AC-6 | 月份照台灣時區切；月底滿 7 天才月結 |
| AC-7 | 不會誤連：防呆少一個條件就中止；沒有 `DATABASE_URL` 就報錯停止；只有 `DATABASE_URL` 加 GitHub 自帶的變數就能跑 |
| AC-8 | 執行紀錄和統計表沒有 email、IP、瀏覽器代碼、帳號編號 |
| AC-9 | 統計頁看得到彙總數字，只有管理員進得去，中英文 |
| AC-10 | 部署成功後自動執行；清理失敗不擋部署，但 workflow 亮紅燈 |
| AC-11 | dev 能塞舊資料、跑清理、核對結果 |
| AC-12 | 政策 2.4、更新日期、人工清理的文件跟程式一致 |
| AC-13 | lint、format:check、type-check、test、build 都過 |
| AC-14 | 每月排程自動跑同一套清理，不部署；可以手動觸發；不是 `main` 就失敗，碰不到資料庫 |
| AC-15 | 排程快被 GitHub 停用、已經被停用時，Marsen 會知道 |

## 1. 資料表

只有數字，沒有個資。migration 只新增兩張表，舊版程式不受影響。

- `stats_monthly`：`month`（`YYYY-MM`，主鍵）、`guest_browsers`、`login_sent`、`login_used`、`closed_at`。**有這個月的一列＝這個月已月結**
- `stats_monthly_sets`：主鍵 `(month, set_id)`，`month` 是外鍵；`guest_started`、`guest_submitted`、`score_sum`、`total_sum`、`perfect`。`set_id` 不設外鍵（跟作答一樣，題組不見了數字還在）

分兩張表：不同瀏覽器數不能跨考卷相加。

## 2. 數字怎麼算

月份一律用台灣時區（`Asia/Taipei`），不看部署機器或使用者的時區。

- **路人的作答**（算開考的月份），兩種擇一：
  - 沒有帳號，而且有瀏覽器代碼
  - 開考早於帳號建立時間（考完才註冊，登入時認領走的），而且帳號沒有管理員、老師角色
- **開考**：上面的筆數
- **交卷**：有交卷時間，而且至少一格不是空白。分數總和、題數總和、滿分次數只算交卷的；滿分要題數大於 0
- **不同瀏覽器**：瀏覽器代碼不重複的數量；已認領的沒有代碼，用帳號代替
- **登入碼**（算建立的月份）：寄出＝筆數，已使用＝有使用時間的

已知誤差（不修）：

- 同一個瀏覽器的作答，一部分被認領、一部分沒有時，會算成 2 個瀏覽器
- 老會員登出後考、月結前又登入認領的，開考時間晚於帳號建立，算不到路人
- 寄信失敗的登入碼也算寄出；登入碼按「重寄」是另一筆
- 月結後才認領或申請刪除的，數字不回改

## 3. 月結

- 月底過後滿 7 天才月結（12 月 → 1 月 8 日 00:00 台灣時間起）
- 範圍：最早有資料（或最早已月結）的月份 → 最後一個到期的月份。已月結的跳過，中間沒資料的寫 0；完全沒資料就不寫
- **一個月一句 SQL，同時寫兩張表**。neon-http 沒有 `db.transaction`，一句 SQL 本身就是全寫或全沒寫
- `ON CONFLICT (month) DO NOTHING RETURNING month`，每份考卷的列從「這次真的寫進去的月份」接出來。所以已月結的月份兩張表都不會再動：明細刪光後重跑不會洗成 0

## 4. 刪除

`now` 整次只取一次，用參數傳進去，不用 SQL 的 `now()`。順序：月結全部到期的月份 → 刪登入碼 → 刪路人作答。月結丟錯就停，不往下刪。

| 資料 | 條件（全部成立才刪） |
|---|---|
| `login_tokens` | 建立早於 180 天前；建立的那個月已月結 |
| `exam_attempts` | 沒有帳號；有瀏覽器代碼；開考早於 2 年前（日曆年）；開考的那個月已月結 |

- 「已月結」寫在刪除那句 SQL 裡面（`EXISTS`），不靠程式的先後順序
- 帳號和瀏覽器代碼都空的作答**不刪**：那是刪帳號留下來的，不在統計裡
- 其他資料表都不碰
- 保存期限是程式裡的常數（`src/domain/stats/monthlyStats.ts`），不加環境變數：改它要經過 PR

## 5. 分層

- `src/domain/stats`：型別、期限和時區的常數、repository port
- `src/application/stats`：`RunStatsCleanup`（給腳本）、`GetMonthlyStats`（給統計頁，查權限）
- `src/infrastructure/persistence/drizzleStatsRepository.ts`：SQL。`db` 必須傳進來，不自己建連線，所以不會載入 `env.ts`（部署時只有 `DATABASE_URL`，載入 `env.ts` 會因為缺其他變數失敗）
- `scripts/db-cleanup.mts`：讀設定、防呆、組裝、印結果

## 6. 防誤連

| | `pnpm db:cleanup`、`pnpm stats:demo` | `pnpm db:cleanup --production` |
|---|---|---|
| 設定從哪來 | `.env.local`、`.env.e2e.local`（同 `pnpm db:seed`） | 只看環境變數，不讀任何 `.env*` |
| 放行條件 | `DATABASE_URL` 的主機等於 `E2E_RESET_DB_HOST`（`checkResetTarget`，不改它） | `GITHUB_ACTIONS=true`、`GITHUB_REF=refs/heads/main`、`DATABASE_URL` 都要有 |

- 打錯參數也中止。`stats:demo` 沒有 `--production`
- 只印月份和筆數。出錯只印步驟和錯誤代碼，不印錯誤物件（裡面可能有連線字串）；repo 是公開的，Actions 紀錄外人看得到

## 7. 什麼時候跑

同一個 `pnpm db:cleanup --production`、同一套防呆，兩個時機。重複跑不影響數字，誰先跑到就誰月結：

- **部署後**：`deploy.yml` 在 Cloud Run 部署成功之後跑。失敗時網站已經是新版，以 `::error::` 說明只有清理失敗，workflow 亮紅燈
- **每月排程**：`monthly-cleanup.yml`，每月 8 日 10:17（台灣時間）。月底滿 7 天是 8 日 00:00，當天就能月結上個月；避開整點，GitHub 整點容易延遲或漏跑。不跑 migration、不部署、不登入 GCP，`DATABASE_URL` 只給清理那一步。第一步擋掉不是 `main` 的

沒清完的，下次部署或下個月排程接著做；晚清一次補完，不會少資料。

### 排程被 GitHub 停用

公開 repo 60 天沒有活動，GitHub 會停用排程，停用後排程自己發不出通知。所以：

- **停用前**：`schedule-watch.yml` 每週看 `main` 最後一個 commit，滿 46 天亮紅燈，GitHub 寄信。46 天加上一週的間隔，離 60 天至少還有一週
- **停用後**：`deploy.yml` 最後一步查兩個排程的狀態，是 `disabled_inactivity` 就亮紅燈，提醒按 Enable workflow。查不到只警告

不採用保活：定期推 commit 要寫入權限，還會弄髒紀錄；用 API 重新啟用，GitHub 沒有說會重算 60 天；現成的保活工具因違反服務條款被停用。放到私有的 Marsen.Backlog 監看可行，但要多改一個 repo。

## 8. 統計頁 `/admin/stats`

- 唯讀，沿用 `setExamAccess`（只有管理員有）；頁面守門一次，use case 再查一次
- 表一每月、表二各考卷，新到舊，沒有篩選、圖表、匯出
- 平均得分率＝分數總和 ÷ 題數總和，沒有人交卷顯示「—」
- 考卷名稱查不到就顯示編號；標記刪除的題組仍顯示名稱

## 9. 在 dev 驗收

`pnpm stats:demo` 塞固定的假資料（記號 `stats-demo`），`pnpm db:cleanup` 清理，`pnpm stats:demo --check` 逐組核對。重跑 `stats:demo` 會先刪掉有記號的資料和假資料那幾個月的統計，不動其他資料。日期相對今天算（每月 15 日中午），任何一天跑都落在同一組月份。

## 任務

- [x] T1：兩張表、月結與刪除的 SQL
  - 影響：`schema.ts`、`drizzle/0022_*`、`domain/stats`、`drizzleStatsRepository.ts`
  - 驗證：`drizzleStatsRepository.pglite.test.ts`（記憶體裡的 PostgreSQL 跑真的 migration 和 SQL）
  - 對應：AC-1～AC-6、AC-8
- [x] T2：清理的流程、腳本、防呆、假資料
  - 影響：`application/stats/runStatsCleanup.ts`、`scripts/db-cleanup.mts`、`scripts/stats-demo.mts`、`scripts/stats/`、`infrastructure/seed/statsDemo.ts`
  - 驗證：單元測試；整套腳本用替身資料庫實跑
  - 對應：AC-5、AC-7、AC-8、AC-11
- [x] T3：統計頁
  - 影響：`application/stats/getMonthlyStats.ts`、`app/[locale]/admin/stats`、`MonthlyStats.tsx`、`navigation.ts`、翻譯檔、`docs/feature-map.md`
  - 驗證：單元測試；dev 上打開 `/admin/stats`
  - 對應：AC-9
- [x] T4：政策、文件
  - 影響：`privacy.ts`、翻譯檔、`docs/personal-data.md`、`docs/deploy-cloud-run.md`、`README.md`
  - 驗證：單元測試；`/privacy` 2.4 的文字和更新日期
  - 對應：AC-12
- [ ] T5：部署流程（已寫好，合併後才驗得到）
  - 影響：`deploy.yml`
  - 驗證：合併後看第一次 Deploy 的「Monthly stats and cleanup」
  - 對應：AC-10
- [ ] T6：每月排程（已寫好，合併後才驗得到）
  - 影響：`monthly-cleanup.yml`、`scheduleWorkflows.test.ts`、文件、統計頁說明
  - 驗證：合併後手動跑一次 Monthly cleanup；2027-01-08 看第一次排程
  - 對應：AC-14
- [ ] T7：60 天停用的通知（已寫好，合併後才驗得到）
  - 影響：`schedule-watch.yml`、`deploy.yml` 最後一步、`scheduleWorkflows.test.ts`、文件
  - 驗證：合併後 Schedule watch 填 0 跑一次，收到信；Deploy 最後一步印出兩個排程的狀態
  - 對應：AC-15

### 產出前對照

- 未被任務負責的 AC：無（AC-13 是每個任務都要過）
- 對不到 AC 的任務：無

## 待釐清

無。
