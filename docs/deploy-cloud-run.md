# 部署到 Cloud Run

網站跑在 Google Cloud Run（台灣機房 asia-east1）；資料在 Neon、錄音在 R2（經 audio-gate 送出）、寄信用 Resend，容器本身不存檔案。

## 環境變數放哪

| 變數 | 唯一源頭 | 怎麼到 Cloud Run |
|---|---|---|
| `DATABASE_URL`（正式資料庫） | GitHub Secret（repo → Settings → Secrets and variables → Actions） | 每次自動部署同步；只改 Secret 時，到 Actions 手動按 Deploy 的 Run workflow（選 `main`） |
| 其他（`AUTH_SECRET`、`AUTH_TOKEN_TTL`、`SIGNUP_GRANT_COUNT`、`INVITE_GRANT_MAX`、`RESEND_API_KEY`、`MAIL_FROM`、`R2_*`、`AUDIO_CDN_BASE`、`AUDIO_PASS_SECRET`、`SITE_URL`、`GOOGLE_CLIENT_ID`、`GOOGLE_CLIENT_SECRET`） | Cloud Run 服務設定 | 用 `gcloud run services update` 直接改（見下面） |

- 本機 `.env.local` 連的是開發用資料庫（Neon dev branch），**不放正式資料庫的連線字串**
- 改其他變數：
  ```
  gcloud run services update learn-english --region asia-east1 \
    --update-env-vars RESEND_API_KEY=re_xxx
  ```

## 上線必作事項

這些設定不在自動部署裡，由 Marsen 手動在 Cloud Run 設定。新增一項就在這裡記一行：

- [ ] 登入碼寄送上限（#349）：`LOGIN_EMAIL_COOLDOWN_SECONDS=60`、`LOGIN_EMAIL_MAX_PER_HOUR=5`、`LOGIN_IP_MAX_PER_HOUR=20`。**必填，沒設新版會啟動失敗**（Cloud Run 保留舊版）；不要放寬，這是防灌信的設定
- [ ] `SET_UNLIST_WAIT_SECONDS=3600`（#364）：題組下架後幾秒才能同編號覆蓋（3600＝1 小時）。**必填，沒設新版會啟動失敗**；不要調短，進行中的考試最晚約 50 分才結束
- [ ] `SIGNUP_GRANT_COUNT=3`（#370）：新會員註冊送幾份考卷。**必填，沒設新版會啟動失敗**（Cloud Run 保留舊版）；調大之後，還沒拿滿的新會員下次看考卷時補到新份數，調小不收回。每週送 1 份是固定的，不用設定
- [ ] `INVITE_GRANT_MAX=5`（#354）：邀請朋友累計最多拿幾份考卷。**必填，沒設新版會啟動失敗**（Cloud Run 保留舊版）；調大之後，已經拿滿的人下次看考卷時補到新上限，調小不收回
- [ ] `FEEDBACK_FORM_URL`：每個角色的頁面（首頁、考試、總覽、審稿、管理）「意見回饋」連到的 Google 表單網址（#333、#278）。不設就不顯示連結；換表單時改這個值。隱私權政策頁不用它，聯絡方式是寫在程式裡的 email（#392）
- [ ] `SITE_URL`（#360）：確認是正式網站對外的網址（`https://…`，就是使用者在網址列看到的那個網域）。canonical、hreflang、Open Graph、`robots.txt`、`sitemap.xml` 的網址都用它，設錯搜尋引擎會收錄到錯的網址
- [ ] Google Search Console（#360）：上線後提交 `<SITE_URL>/sitemap.xml`；網址改成帶語言（`/zh-TW/…`、`/en/…`），舊網址會 307 導到帶語言的網址
- [ ] 用 Google 登入（#386）：建 Google 用戶端，設 `GOOGLE_CLIENT_ID`、`GOOGLE_CLIENT_SECRET`，步驟見下一節「用 Google 登入」。**兩個要一起設**，只設一個新版會啟動失敗；都不設照常啟動，只是沒有「用 Google 繼續」按鈕

### 用 Google 登入（#386）

全部在網頁上操作：<https://console.cloud.google.com/auth/overview>，左上角先選對專案。

**1. 第一次設定（Google Auth Platform，整個專案做一次）**

1. 按 Get started：App name 填「Marsen's Pro」（和 AIris 共用）、選支援 email；Audience 選 **External**；填聯絡 email，完成
2. 左邊 **Data Access** → Add or remove scopes：只勾 `openid`、`…/auth/userinfo.email`。不要加別的，加了敏感的 scope 就要送審
3. 左邊 **Branding** → Authorized domains：加正式網站的網域（例如 `marsen.me`；本機的 `localhost` 不用加）。**Logo 不要上傳**：有 logo 就要通過品牌驗證才會顯示
4. 左邊 **Audience** → Publishing status：
   - 只要 `openid`、`email` 時，停在 **Testing** 也是任何 Google 帳號都能登入：不用加測試名單、不會看到警告、授權不會 7 天到期（Google 對這幾個基本 scope 的例外，見 <https://support.google.com/cloud/answer/15549945>）
   - 要按 **Publish app** 改成 In production，Google 規定 Branding 要填首頁和**隱私權政策**網址，先做完下面第 5 步
   - 沒通過品牌驗證時，選帳號的畫面顯示的是網域，不是 App 名稱，不影響登入

**2. 建用戶端（本機、正式各建一個，本機的金鑰外流不會影響正式）**

左邊 **Clients** → Create client → Application type 選 **Web application** → Authorized redirect URIs 填一個，要**完全一樣**（http／https、port、結尾沒有 `/`）；Authorized JavaScript origins 不用填：

| 用戶端 | Authorized redirect URI |
|---|---|
| 本機 | `http://localhost:3100/auth/google/callback` |
| 正式 | `<SITE_URL>/auth/google/callback`（例如 `https://learn.marsen.me/auth/google/callback`） |

按 Create 後會顯示 Client ID 和 Client secret。**secret 只有這時候看得到**，當下就存好；沒存到就在用戶端裡加一組新的 secret。

**3. 放金鑰**

- 本機：平常目錄的 `.env.local` 加 `GOOGLE_CLIENT_ID=…`、`GOOGLE_CLIENT_SECRET=…` 兩行，重開 `pnpm dev`
- 正式：Cloud Run → learn-english → Edit & deploy new revision → Variables & Secrets，兩個一起加，再 Deploy

**4. 確認**

1. 開無痕視窗到 `<SITE_URL>/login`（本機是 `http://localhost:3100/login`），最上面有「用 Google 繼續」
2. 按下去、選一個 Google 帳號 → 回到網站而且已經登入
3. 用另一個從沒登入過、也沒加進測試名單的 Google 帳號再試一次 → 一樣登入得了，是新的學生帳號

不對的時候：

| 看到 | 原因 |
|---|---|
| Google 的畫面寫 `redirect_uri_mismatch` | 跳轉網址跟第 2 步登記的不完全一樣，或剛改完還沒生效（要 5 分鐘到幾小時） |
| 回到登入頁說「Google 登入沒有完成」 | 看 log 的 `[googleLogin]`：`invalid_client` 是 secret 貼錯；`階段=state` 是超過 10 分鐘、重整，或不是從 `SITE_URL` 那個網址開的 |
| 本機按了一直沒有完成 | 要從 `http://localhost:3100` 開，不能用 `127.0.0.1` 或區網 IP（手機連不到，手機要在正式網站測） |
| 沒有按鈕 | 兩個變數沒設到，或在 LINE、Facebook、Instagram 的內建瀏覽器裡（Google 不准，只留登入碼） |

**5. 填 Branding、送驗證（#392，要改成 In production 或讓畫面顯示 App 名稱時才做）**

**現在先不做**（Marsen 2026-12-23）：先維持 Testing，不送驗證。等總站（marsen/Marsen.Backlog#394）做好，下面第 3 步的首頁、隱私權政策改填總站的網址，再送驗證。

先確認：

- 新版已上線，開無痕視窗打得開 `<SITE_URL>/en` 和 `<SITE_URL>/en/privacy`
- 政策頁最下面的聯絡 email `admin@marsen.me` 收得到信（從別的信箱寄一封試試）：申請刪除資料也寄到這裡

步驟：

1. 驗證網域：用這個 GCP 專案的 Owner 或 Editor 帳號開 <https://search.google.com/search-console> → 新增資源 → 選 **Domain（網域）**、填 `marsen.me` → 把它給的 TXT 記錄加到 Cloudflare DNS → 回來按驗證
2. Google Auth Platform → 左邊 **Branding** → Authorized domains：有 `marsen.me`（第 1 步加過就不用再加）
3. 同一頁 App domain：
   - Application home page：`<SITE_URL>/en`
   - Application privacy policy link：`<SITE_URL>/en/privacy`
   - 要填帶語言的網址；不帶語言的（`<SITE_URL>`、`<SITE_URL>/privacy`）會轉址，不要填
   - Terms of service 沒有這一頁，留空
4. 按 Save，再按 **Verify Branding**，通常幾分鐘有結果：**Ready to publish** 就按 **Publish branding**（7 天內要按，過了要重新驗證，見 <https://support.google.com/cloud/answer/15549049>）；**Need to fix issues** 就按 View issues 看原因，改好再送一次
5. 左邊 **Audience** → **Publish app**，改成 In production

Google 的規定：<https://support.google.com/cloud/answer/15549049>、<https://support.google.com/cloud/answer/13464321>（首頁要有政策連結，而且跟 Branding 填的是同一頁）。

收集的資料、cookie、外部服務有變動時，政策頁要一起改：文字在 `messages/*.json` 的 `privacy`，順序和最後更新日在 `src/presentation/content/privacy.ts`。

有人寄信申請刪除帳號或查詢資料：照 `docs/personal-data.md` 處理。

**之後要記得**

- 換網域：`setup-custom-domain.sh switch` 會改 `SITE_URL`，**之前**先到正式用戶端加新網域的跳轉網址、Authorized domains 加新網域，不然 Google 登入會壞；Branding 的首頁、隱私權政策網址也要換成新網域
- 用戶端 6 個月沒人用，Google 會自動刪除；刪掉後要重建一個、換金鑰

## 每次更新

推上 main、CI 通過後，GitHub Actions 自動執行（`.github/workflows/deploy.yml`）。只改文件（`docs/`、Markdown）或出題工具（`generator/`）的 push，main 上的 CI 不跑，也就不部署；PR 上的 ci 只改這些時會跳過檢查直接通過，這種結果不會拿來部署（Deploy 只認 push 觸發的 CI）：

1. 檢查 GitHub Secret `DATABASE_URL` 有設定
2. `pnpm db:migrate`（正式資料庫）；失敗就停在這裡，不部署
3. 部署到 Cloud Run，同時把 `DATABASE_URL` 同步到服務上
4. `pnpm db:cleanup --production`：月結統計、清理過期資料（見下一節）。失敗時 workflow 是紅的，但網站已經是新版
5. 檢查每月排程有沒有被 GitHub 停用（見下一節）。被停用時 workflow 是紅的，網站一樣已經是新版

也可以在 GitHub 的 Actions → Deploy 手動按 Run workflow，分支選 `main`；選別的會直接失敗，不跑 migration、不部署。這個檢查寫在所選分支自己的 `deploy.yml` 裡，還沒合進這個改動的舊分支擋不住，不要選。

### 統計與清理（#402）

兩個時機會自動跑，做的事一樣，重複跑不影響數字：

- 每次部署之後：Deploy 的「Monthly stats and cleanup」
- 每月 8 日 10:17（台灣時間，GitHub 可能晚一點）：Actions 的 **Monthly cleanup**（`.github/workflows/monthly-cleanup.yml`）。不部署網站、不跑 migration

做的事：

1. 月結：每個月（台灣時區）結束滿 7 天後，把路人開考、交卷、分數、登入碼的數字存進 `stats_monthly`、`stats_monthly_sets`。已月結的不再改。管理員在 `/admin/stats` 看
2. 刪除過期、而且那個月已月結的明細：登入碼紀錄滿 180 天、沒有帳號的路人作答滿 2 年。會員的作答和其他資料表都不動。**刪掉就救不回來**

紀錄只有月份和筆數（repo 是公開的，Actions 紀錄外人看得到）。

**紅了**：網站不用回滾，也不必重新部署。打開那次執行的「Monthly stats and cleanup」，看停在哪裡和錯誤代碼。要重跑：Actions → Monthly cleanup → Run workflow，選 `main`。

| 看到 | 怎麼辦 |
|---|---|
| `停在「月結」`、`「刪登入碼紀錄」`、`「刪路人作答」` | 通常是資料庫一時連不上：重跑 Monthly cleanup。月結失敗時一筆都沒刪；已月結的數字不變，會從沒做完的接著做 |
| 剛合併有 migration 的 PR，錯誤代碼 `42P01` 或 `42703` | 正式資料庫還沒有新的資料表或欄位：等 Deploy 跑完再重跑 |
| 再跑還是一樣 | 錯誤代碼是 5 碼的查 PostgreSQL 的錯誤代碼表，交給 Claude 修。不急，晚清沒關係 |
| `中止：…` | 防呆擋下來的，照訊息看缺哪個條件（只有 GitHub Actions 在 `main` 上、有 `DATABASE_URL` 才會跑） |

**排程被停用**：公開 repo 60 天沒有活動，GitHub 會停用排程。晚清不會少資料，下次跑會一次補完。

| 看到 | 怎麼辦 |
|---|---|
| **Schedule watch** 紅燈（每週一檢查，`main` 滿 46 天沒有 commit 就通知，GitHub 會寄信） | 快停用了。最近會合併 PR 就不用理；不會的話，停用後照下一列做 |
| Deploy 的「Check schedules are enabled」紅燈，或 Actions 裡看到排程已停用 | 到 Actions 左邊點 Monthly cleanup、Schedule watch，各按一次 **Enable workflow**。之後還是沒有 commit 的話，Schedule watch 會每週繼續紅，不用理 |

Monthly cleanup、Schedule watch 手動跑都要選 `main`，選別的會直接失敗。這個檢查寫在所選分支自己的檔案裡：分支把檢查改掉就擋不住，所以不要選別的分支。

在 dev 試：`pnpm stats:demo`、`pnpm db:cleanup`，見 `README.md`。規則和已知誤差：`docs/402-…/designs/design-stats-cleanup.md`。

### 升級 Next.js（#393）

合併到 main 就會自動部署，挑沒人考試的時段合併。升級的 PR 不放 migration，壞了可以直接回滾；不用改環境變數。

1. **合併前**：到 Cloud Run 網頁 → learn-english → Revisions（修訂版本），記下目前拿 100% 流量的 revision 名稱
2. **上線後**：在同一個服務看 Logs 有沒有新的錯誤、Metrics 的記憶體有沒有接近上限（512Mi）。16.4 起 log 裡的錯誤類別名稱會變短（例如 `f$ [Error]`），是正常的
3. **壞了**：先在 Revisions → Manage traffic 把 100% 流量切回第 1 步記下的 revision，再 revert 那個 PR
4. **修好後**：流量要切回「Latest healthy revision」（最新版），不然之後的部署都不會生效

16.2.7 → 16.5.3 是為了修資安漏洞（[GHSA-p3m5-59mp-jv5r](https://github.com/vercel/next.js/security/advisories/GHSA-p3m5-59mp-jv5r)），回滾等於回到有漏洞的版本，只能當暫時的，要盡快修好再上線。

### migration 的規則

migration 跑完到新版上線之間，舊版程式還在服務；新版部署失敗時，舊版也會繼續跑。所以 migration 要讓舊版程式還能用：

- 加欄位、加資料表：一次上線
- 刪欄位、改名（刪資料表也一樣）：分兩次。第一次上線先讓程式不再用它，第二次再刪掉

第二次的 migration（有 `DROP COLUMN`、`RENAME`、`DROP TABLE`）要在 SQL 檔裡加一行註記，寫第一次上線是哪個 PR 或 migration（要已經上線）：

```sql
-- 分兩次上線：#123（0012_stop_legacy_review_notes 已讓程式不再用 audio_note）
ALTER TABLE "exam_set_reviews" DROP COLUMN "audio_note";
```

沒有註記 `pnpm test` 會失敗（`src/infrastructure/db/migrations.test.ts`）。註記規則之前就上線的 `0013_drop_legacy_review_notes.sql` 列在測試的例外清單（已在正式資料庫跑過，不改檔案）。

回滾注意（#345 `exam_sets.deleted_at`）：新版刪題組只是標記刪除，同時改成下架。回到 #345 之前的版本時，已刪除的題組會重新出現在題組清單（下架狀態，沒人考得到）；要再刪一次就是舊版的真刪。

回滾注意（#354 邀請朋友）：回到 #354 之前的版本時，管理員帳號明細的來源會顯示 `examSet.holdingSource.invite` 這種原始 key，不會當掉；已經送出的考卷照常能考，舊版期間註冊的不記邀請。

## 第一次建立服務（服務已經存在就不用做）

自動部署只會更新既有的服務。服務不見了、或要搬到新專案時，先手動建一次：

```
gcloud run deploy learn-english --source . --region asia-east1 \
  --allow-unauthenticated --memory 512Mi --cpu 1 \
  --min-instances 0 --max-instances 3 --timeout 60
```

- 第一次會問要不要啟用 Cloud Run、Cloud Build、Artifact Registry，回答 y
- 建好後用上面「改其他變數」的方式補上環境變數，再到 GitHub 跑一次 Deploy（同步 `DATABASE_URL`）

## 設定自動部署（只要做一次）

`bash scripts/setup-github-deploy.sh`

- 建部署專用的服務帳號 `github-deployer`，只給部署需要的權限
- 用 Workload Identity Federation：GitHub 不存任何 GCP 金鑰，而且只有這個 repo 的 main 能部署
- 有裝 `gh` 會自動設定 GitHub 的 repository variables（`GCP_PROJECT`、`GCP_DEPLOY_SA`、`GCP_WIF_PROVIDER`）
- 自動部署只會同步 `DATABASE_URL`；其他環境變數用 `gcloud run services update` 改

## 接上自己的網域（例如 learn.marsen.me）

1. 驗證網域擁有權（一次）：`gcloud domains verify marsen.me`，照網頁指示在 Cloudflare 加 TXT 記錄
2. `bash scripts/setup-custom-domain.sh map learn.marsen.me`，把印出來的記錄加到 Cloudflare DNS（DNS only，灰色雲）
3. 等 https://learn.marsen.me 打得開（憑證 15 分鐘到 1 小時）
4. 有開 Google 登入的話，先到 Google 用戶端加 `https://learn.marsen.me/auth/google/callback`（見「用 Google 登入」）
5. `bash scripts/setup-custom-domain.sh switch learn.marsen.me`（登入信改用這個網址）

## 設定

- 沒人用時自動關機（不收費），第一個人進來要等幾秒（冷啟動）
- 最多開 3 台，避免被灌爆時費用失控
- 環境變數存在 Cloud Run 服務設定裡（`DATABASE_URL` 由 GitHub Secret 同步）
