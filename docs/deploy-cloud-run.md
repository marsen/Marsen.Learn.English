# 部署到 Cloud Run

網站跑在 Google Cloud Run（台灣機房 asia-east1）；資料在 Neon、錄音在 R2（經 audio-gate 送出）、寄信用 Resend，容器本身不存檔案。

## 環境變數放哪

| 變數 | 唯一源頭 | 怎麼到 Cloud Run |
|---|---|---|
| `DATABASE_URL`（正式資料庫） | GitHub Secret（repo → Settings → Secrets and variables → Actions） | 每次自動部署同步；只改 Secret 時，到 Actions 手動按 Deploy 的 Run workflow |
| 其他（`AUTH_SECRET`、`AUTH_TOKEN_TTL`、`SIGNUP_GRANT_COUNT`、`INVITE_GRANT_MAX`、`RESEND_API_KEY`、`MAIL_FROM`、`R2_*`、`AUDIO_CDN_BASE`、`AUDIO_PASS_SECRET`、`SITE_URL`） | Cloud Run 服務設定 | 用 `gcloud run services update` 直接改（見下面） |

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
- [ ] `FEEDBACK_FORM_URL`：每個角色的頁面（首頁、考試、總覽、審稿、管理）「意見回饋」連到的 Google 表單網址（#333、#278）。不設就不顯示連結；換表單時改這個值
- [ ] `SITE_URL`（#360）：確認是正式網站對外的網址（`https://…`，就是使用者在網址列看到的那個網域）。canonical、hreflang、Open Graph、`robots.txt`、`sitemap.xml` 的網址都用它，設錯搜尋引擎會收錄到錯的網址
- [ ] Google Search Console（#360）：上線後提交 `<SITE_URL>/sitemap.xml`；網址改成帶語言（`/zh-TW/…`、`/en/…`），舊網址會 307 導到帶語言的網址

## 每次更新

推上 main、CI 通過後，GitHub Actions 自動執行（`.github/workflows/deploy.yml`）。只改文件（`docs/`、Markdown）或出題工具（`generator/`）的 push，main 上的 CI 不跑，也就不部署；PR 上的 ci 只改這些時會跳過檢查直接通過，這種結果不會拿來部署（Deploy 只認 push 觸發的 CI）：

1. 檢查 GitHub Secret `DATABASE_URL` 有設定
2. `pnpm db:migrate`（正式資料庫）；失敗就停在這裡，不部署
3. 部署到 Cloud Run，同時把 `DATABASE_URL` 同步到服務上

也可以在 GitHub 的 Actions → Deploy 手動按 Run workflow。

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
4. `bash scripts/setup-custom-domain.sh switch learn.marsen.me`（登入信改用這個網址）

## 設定

- 沒人用時自動關機（不收費），第一個人進來要等幾秒（冷啟動）
- 最多開 3 台，避免被灌爆時費用失控
- 環境變數存在 Cloud Run 服務設定裡（`DATABASE_URL` 由 GitHub Secret 同步）
