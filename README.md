# Marsen.Learn.English

雅思聽力練習網站（Next.js + TypeScript，架構同 Becca.Surf.App）。規範見 `CLAUDE.md`。

## 本機跑起來

```bash
pnpm install
cp .env.example .env.local   # 填 DATABASE_URL（開發用的 Neon dev branch）、AUTH_SECRET（說明在檔案裡）
pnpm dev                     # http://localhost:3100/login
```

- 開發伺服器固定用 **3100** port，避免跟其他專案（Arsenal、Becca 用 3000）撞在一起；`SITE_URL` 也設成 3100
- `pnpm dev` 帶 `--no-server-fast-refresh`（仍用 Turbopack，不用改 `--webpack`）：Next 16.2.7 時開發伺服器偶爾以 `RangeError: Map maximum size exceeded` 當掉（marsen/Marsen.Backlog#390）。升到 16.5.3 後先留著：當掉從沒重現過，沒辦法證明已經修好；上游的 [#85666](https://github.com/vercel/next.js/issues/85666)、[#99983](https://github.com/vercel/next.js/issues/99983) 也還開著；代價只是改伺服器端程式後重載可能慢一點。穩定一段時間後再另案拿掉
- 一定要有資料庫：`DATABASE_URL` 沒設定就啟動失敗（本機和正式環境都一樣，不再有記憶體資料模式）。本機連開發用的資料庫（Neon 的 dev branch），不要連正式資料庫
- 錄音沒設定 R2 時要設 `AUDIO_LOCAL_DIR`。沒設 `RESEND_API_KEY` 時登入碼直接顯示在登入頁
- 記憶體版 repository（`infrastructure/persistence/inMemory*`）只給測試用

## 本機 DB Migration

```bash
pnpm db:migrate   # 在 Neon 建好所有資料表（不動資料）
```

## dev 種子資料（`pnpm db:seed`，#384）

把 **dev** 資料庫清空重建成一套日常可用的資料（`pnpm e2e:guest` 重建時也用同一支，跑完 dev 也是這套）：

```bash
cd /Users/marsen/Repo/Marsen/Marsen.Learn.English && pnpm db:seed
```

**要準備的設定**（放平常目錄的 `.env.e2e.local`，不進 git；也可以用 shell 環境變數）：

- `SEED_OWNER_EMAIL`：你登入用的 email，建成管理員＋老師。沒設就中止（不寫預設值）
- `E2E_RESET_DB_HOST`：dev branch 的主機名稱（同 `pnpm e2e:guest`，見下一節）。`DATABASE_URL` 的主機名稱要跟它一樣才放行
- `SEED_QG_RESULTS`（可不設）：出題工具的 results 資料夾，沒設用平常目錄的 `generator/results`。只讀 `out/exams/*/{set.json,audio.mp3}`，不改、不搬、不上傳
- 設定的順序（`prepareE2eEnv`）：shell 環境變數 ← `.env.local` 覆蓋 ← `.env.e2e.local` 覆蓋（各自先找執行的目錄，沒有再找平常目錄）。所以 `SEED_QG_RESULTS`、`SEED_OWNER_EMAIL` 寫在設定檔時，shell 給的同名變數**沒有效果**（例如 `SEED_QG_RESULTS=/別的路徑 pnpm db:seed` 不會蓋過檔案裡的）；要臨時換就先改檔案；`R2_*`、`AUDIO_CDN_BASE`、`AUDIO_PASS_SECRET` 一律拿掉，錄音放本機

**會建出來的資料**：

| 帳號                        | 角色         |                                                           |
| --------------------------- | ------------ | --------------------------------------------------------- |
| `SEED_OWNER_EMAIL` 的 email | 管理員＋老師 | 上傳者                                                    |
| `seed-teacher@example.com`  | 老師         |                                                           |
| `seed-student@example.com`  | 學生         | 已擁有 Test 002、003（第一次看考卷清單時註冊送補到 3 份） |

| 考卷                                                                | 狀態 | 開放對象 |
| ------------------------------------------------------------------- | ---- | -------- |
| Test 001（照標題排序的第 1 份合格完整考卷，四段 40 題，路人主線用） | 合格 | 公開     |
| Test 002～006                                                       | 合格 | 上架     |
| Test 007                                                            | 待審 | 上架     |

**登入**：到 `/login` 輸入上面的 email →「寄登入碼」→ 沒設 `RESEND_API_KEY` 時登入碼直接顯示在登入頁（也印在 dev server 終端機的 `[dev-mail] 登入碼 → …`）。有設 Resend 會真的寄信，`example.com` 收不到。跑完會印出各帳號（你的那個只寫「SEED_OWNER_EMAIL 設定的 email」）。

**錄音**：寫到平常目錄的 `AUDIO_LOCAL_DIR`（沒設用 `.data/audio`；相對路徑以平常目錄為準）。同一份考卷每次的檔名一樣，重跑會覆蓋，不會越堆越多。**3100 要播得到這些錄音**：平常目錄的 `.env.local` 要拿掉（或註解）`R2_*`、`AUDIO_CDN_BASE`、`AUDIO_PASS_SECRET`，並設 `AUDIO_LOCAL_DIR`，改完重開 `pnpm dev`。

**會中止、不碰資料庫的情況**（結束碼 1）：`SEED_OWNER_EMAIL` 沒設；連線不是 dev（同 `pnpm e2e:guest` 的防呆）；找不到 `<results>/out/exams`（印出找的路徑）；合格的完整考卷不到 7 份（印出份數和每份跳過的原因）。

照做會出現、不用理的提示：`[seed] 設定：…`／`[seed] 覆蓋：…`（只印讀了哪個檔）、drizzle-kit 的 `Warning  '@neondatabase/serverless' can only connect to remote Neon…`、dotenv 的 `◇ injected env (N) from .env.local // tip: …`。設計：`docs/384-…/designs/design-dev-seed.md`

```bash
pnpm test     # 單元測試
pnpm lint     # 含分層規則檢查
pnpm build
```

## 每月統計與清理（#402）

部署後和每月 8 日的排程自動跑（`docs/deploy-cloud-run.md`「統計與清理」），數字在 `/admin/stats`。在 dev 驗收，防呆和要準備的設定同 `pnpm db:seed`（`DATABASE_URL`、`E2E_RESET_DB_HOST`）：

```bash
pnpm stats:demo          # 塞十幾筆假資料，印出清理後應該看到的數字
pnpm db:cleanup          # 月結統計、刪過期的登入碼紀錄和路人作答
pnpm stats:demo --check  # 逐組核對該刪的刪了、該留的還在
```

- `stats:demo` 不清空資料庫。重跑時只刪上次的假資料（記號 `stats-demo`），和假資料那幾個月的統計。要整個清掉假資料就跑 `pnpm db:seed`（會清空 dev）
- 隔月再跑 `stats:demo` 時，上次只有登入碼的假月份統計會留著，統計頁會比印出來的多幾個有數字的月份，不用理。要完全乾淨就跑 `pnpm db:seed`（會清空整個 dev）
- `db:cleanup` 會真的刪 dev 裡過期的資料，不只假資料
- `db:cleanup --production` 只給 GitHub Actions 用，本機會中止

## 路人主線實跑（Playwright，#378）

**第一次**（已經有就略過）：在平常目錄建 `.env.e2e.local`（被 `.gitignore` 的 `.env*.local` 擋掉），一行，填 dev branch 的主機名稱（`DATABASE_URL` 裡 `@` 後面、第一個 `:` 或 `/` 前面那段）：

```bash
echo 'E2E_RESET_DB_HOST=<dev branch 的主機名稱>' > /Users/marsen/Repo/Marsen/Marsen.Learn.English/.env.e2e.local
```

**每次跑**（3100 不用關）：

```bash
cd /Users/marsen/Repo/Marsen/Marsen.Learn.English && pnpm e2e:guest
```

在平常目錄呼叫時，腳本自己在系統暫存資料夾開一個暫時的 worktree（detached，目前的 HEAD；沒 commit 的改動不算）→ `pnpm install` → 在裡面跑完整流程 → 截圖複製回平常目錄的 `e2e/.output/` → 移除暫時 worktree（成功、失敗、Ctrl-C 都移除）。平常目錄只多出不進 git 的 `e2e/.output/`、錄音（`AUDIO_LOCAL_DIR`，#384）和瀏覽器快取 `node_modules/.cache/ms-playwright/`，`git status` 保持乾淨，也不在平常目錄 build。要測別的分支，先在平常目錄切過去再跑。

完整流程：（第一次）裝 Chromium → 檢查連線是 dev → 確認 3378 沒人用、執行目錄沒有別的 `next dev` → **清空資料庫**、migration、dev 種子資料（`pnpm db:seed` 同一支）→ 在 **3378** 起網站 → 桌面與 375px 各跑一遍「考卷清單 → 開考 → 作答 → 交卷 → 成績頁」→ 印摘要 → 關掉網站（失敗也會關）。

**設定**（不用複製、不用改 `.env.local`）：讀平常目錄的 `.env.local`，再用平常目錄的 `.env.e2e.local` 覆蓋（暫時 worktree 裡不放、也不讀任何 `.env*`，用環境變數 `E2E_ENV_DIR` 指回平常目錄）。腳本自己會：

- 拿掉 `R2_*`（以及要先有 R2 的 `AUDIO_CDN_BASE`、`AUDIO_PASS_SECRET`），錄音放本機
- `AUDIO_LOCAL_DIR` 沒設時用 `.data/audio`；相對路徑以**平常目錄**為準（跟 `pnpm db:seed` 一樣，#384），3378 的網站也讀同一個絕對路徑；錄音留著，不跟暫時 worktree 一起刪
- `next dev` 會自己讀執行目錄的 `.env*`，所以**執行目錄自己的 `.env*` 不能有 `R2_*`**（有就中止，不碰資料庫）。暫時 worktree 是新 checkout，沒有 `.env.local`
- 只准 `DATABASE_URL` 的主機名稱等於 `E2E_RESET_DB_HOST`：沒設、不相符、`NODE_ENV=production` 都中止，不碰資料庫。**`DATABASE_URL` 只准 Neon 的 dev branch**，腳本會把它指的資料庫整個砍掉重建（3100 的登入也會失效）

在別的 worktree（不是平常目錄）呼叫時，就直接在那個目錄跑，不再開暫時 worktree；設定一樣先找那個目錄、沒有再找平常目錄。

會中止、不碰資料庫的情況（結束碼 1，訊息寫原因和怎麼處理）：上面的設定不對；執行目錄自己的 `.env*` 有 `R2_*`；port 3378 已經有程序在 listen（只綁 `127.0.0.1` 或只綁 `::`/`::1` 的也算，用 `lsof -nP -iTCP:3378 -sTCP:LISTEN` 找）；執行目錄已經有別的 `next dev`（訊息會寫 pid）。

看結果：

- 最後的「路人主線摘要」：桌面、375px 各一行 ✓ 就是通過，結束碼 0。失敗時寫出哪一步、桌面或 375px，結束碼 1
- 截圖：平常目錄的 `e2e/.output/<desktop|mobile-375>/01～05-*.png`（跑到 Playwright 才會覆蓋，結尾印 `[e2e] 截圖：…`；在那之前就中止的話，留著的是上一次的，不進 git）。失敗當下的截圖在 `e2e/.output/test-results/`
- 資料：dev 種子資料（上一節 `pnpm db:seed` 那一套，所以也要設 `SEED_OWNER_EMAIL`、考卷來源要找得到）。路人看得到的只有公開的那份完整考卷（Test 001，編號跟著出題工具的資料，spec 從資料庫找公開的那一份）。四段翻頁作答，要填的答案和預期分數從資料庫的答案卡算（`e2e/guestAnswers.ts`：題號 4 的倍數填錯，其他填對，40 題預期 30/40），成績頁 40 張卡

照做會出現、不用理的提示：

- `[e2e] 在暫時 worktree 跑：…`、`[e2e] 截圖：…`：暫時 worktree 和截圖的位置
- `git worktree add` 的 `Preparing worktree (detached HEAD …)`、`HEAD is now at …`
- `[e2e] 設定：…`、`[e2e] 覆蓋：…`：讀了哪兩個檔（只印路徑）。寫「找不到」時接著會中止說缺哪個設定
- dotenv 的 `◇ injected env (N) from .env.local // tip: …`（tip 的內容每次不一樣；在暫時 worktree 裡可能是 0 或不出現，設定已經用環境變數帶進去）
- drizzle-kit 的 `Warning  '@neondatabase/serverless' can only connect to remote Neon/Vercel Postgres/Supabase instances through a websocket`
- `pnpm install` 的 `Ignored build scripts: @parcel/watcher, @swc/core, esbuild…`
- 第一次跑時 Playwright 下載 Chromium（Chrome Headless Shell、FFmpeg）的進度條
- `pnpm install` 在暫時 worktree 的安裝輸出（套件從 pnpm 的快取連過去，通常幾秒）
- `next dev` 印到 stderr 的 `⚠ Warning: Next.js inferred your workspace root, but it may not be correct. We detected multiple lockfiles and selected the directory of …/pnpm-workspace.yaml as the root directory. …`（checkout 放在平常目錄底下時才出現，例如 `.claude/worktrees/` 裡）

不進 `pnpm test`、不進 CI。只裝瀏覽器：`pnpm e2e:install`（裝進執行目錄的 `node_modules`；在平常目錄跑 `pnpm e2e:guest` 時用的是 `node_modules/.cache/ms-playwright`，第一次會自己下載）。設計：`docs/378-…/designs/design-guest-e2e.md`

## 接上 Neon 與 Resend（上線前）

1. Neon 建專案，把連線網址填進 `.env.local` 的 `DATABASE_URL`
2. `pnpm db:migrate` 建表。**正式環境不跑 `pnpm db:seed`**（會清空資料庫，防呆也會擋）；正式環境建管理員的做法另開工作項
3. Resend 驗證 `marsen.me` 網域，填 `RESEND_API_KEY` 與 `MAIL_FROM`
4. 正式環境部署到 Cloud Run（main 的 CI 通過後自動部署），設定見 `docs/deploy-cloud-run.md`

## 出題工具（generator/）

Python，需要 [uv](https://docs.astral.sh/uv/)（`brew install uv`）。完整說明見 `generator/README.md`。

```bash
cd generator
uv sync                         # 第一次：建立 .venv
uv run python -m src doctor     # 檢查這台機器能做什麼
uv run ruff check . && uv run pytest -q
```

- 原本的 Question.Generator repo，用 `git subtree` 併進來，歷史保留；原本的 Question.Generator 資料夾已不再使用
- 指令一律 `cd generator && uv run …`；`pnpm format` 不碰 generator
- 驗收：`uv run ruff check . && uv run pytest -q`；husky 只跑 vitest，pytest 靠 GitHub Actions（`.github/workflows/python.yml`）
- 本機大檔（results、kokoro models、mixed 的 .venv；錄音片段 #330 起在 results 的題組資料夾裡）不進 git，放在 Marsen 目錄的 `generator/` 底下；worktree 用 `QG_RESULTS`、`QG_MIXED_PYTHON` 或 symlink 指回那裡

## 工作室（Sets 頁的「修改」，#291）

入口只有 Sets 頁：本機才多一欄「修改」，進 `/admin/sets/<編號>/edit` 審題、逐片聽錄音、重錄、選版、打包，背後呼叫 `generator/` 的指令（設計：`generator/docs/291-…/designs/studio.md`）。

- `.env.local` 設 `STUDIO_QG_RESULTS=<results 資料夾>` 才有；正式環境（`NODE_ENV=production`）設了也不開
- 要能執行 `uv`；重錄要 `generator/speech/mixed/.venv`（worktree 裡 symlink 回 Marsen 目錄的 `generator/`）；錄好的片段在題組資料夾（#330），跟著 `STUDIO_QG_RESULTS` 走
- 只有管理員（`useStudio`）；工作室的按鈕會改出題資料夾：在團隊的 worktree 測試時，指到複製出來的資料夾，不要指到 Marsen 的正式資料夾

## 舊版

改寫前的純 JS 版本（候補頁 /listening、/fluency、舊 /exam、review/、api/、意見回饋表單）已刪除，要參考時從 git 歷史拿：最後還在的 commit 是 `dad7a51`（`git show dad7a51:legacy/<路徑>`）。
