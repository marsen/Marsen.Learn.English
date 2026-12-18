# Marsen.Learn.English

雅思聽力練習網站（Next.js + TypeScript，架構同 Becca.Surf.App）。規範見 `CLAUDE.md`。

## 本機跑起來

```bash
pnpm install
cp .env.example .env.local   # 填 DATABASE_URL（開發用的 Neon dev branch）、AUTH_SECRET（說明在檔案裡）
pnpm dev                     # http://localhost:3100/login
```

- 開發伺服器固定用 **3100** port，避免跟其他專案（Arsenal、Becca 用 3000）撞在一起；`SITE_URL` 也設成 3100
- 一定要有資料庫：`DATABASE_URL` 沒設定就啟動失敗（本機和正式環境都一樣，不再有記憶體資料模式）。本機連開發用的資料庫（Neon 的 dev branch），不要連正式資料庫
- 錄音沒設定 R2 時要設 `AUDIO_LOCAL_DIR`。沒設 `RESEND_API_KEY` 時登入碼直接顯示在登入頁
- 記憶體版 repository（`infrastructure/persistence/inMemory*`）只給測試用

## 本機 DB Migration

```bash
pnpm db:migrate   # 在 Neon 建好所有資料表
pnpm db:seed      # 建立 admin@marsen.me（管理員＋老師）
```

用 `admin@marsen.me` 登入：按「寄登入碼給我」→ 頁面會直接顯示登入碼（開發模式不真的寄信）→ 輸入登入碼。

```bash
pnpm test     # 單元測試
pnpm lint     # 含分層規則檢查
pnpm build
```

## 路人主線實跑（Playwright，#378）

一行跑完：（第一次）把 Chromium 裝進 `node_modules` → 檢查連線是 dev → 確認 3378 沒人用、這個目錄沒有別的 `next dev` → **清空資料庫**、migration、seed → 在 **3378** 起網站 → 桌面與 375px 各跑一遍「考卷清單 → 開考 → 作答 → 交卷 → 成績頁」→ 印摘要 → 關掉網站（失敗也會關）。

**同一個目錄不能同時有別的 `next dev`**：Next 16 同一個目錄只能跑一個 `next dev`（`.next/dev/lock`），平常目錄的 3100 還開著時 3378 起不來。腳本會在清資料庫之前檢查，有就中止、不碰資料庫。

**設定**（不用複製、不用改 `.env.local`）：腳本讀 `.env.local`，再用 `.env.e2e.local` 覆蓋。每個檔先找執行的目錄，沒有就找主 checkout（平常目錄），所以在另一個 worktree 跑也讀得到平常目錄的設定。腳本自己會：

- 拿掉 `R2_*`（以及要先有 R2 的 `AUDIO_CDN_BASE`、`AUDIO_PASS_SECRET`），錄音放本機
- `AUDIO_LOCAL_DIR` 沒設時用 `.data/audio`；相對路徑以執行的目錄為準（寫成絕對路徑的話，範例錄音會寫到那裡）
- `next dev` 會自己讀執行目錄的 `.env*`，會把 R2 讀回去，所以**執行目錄自己的 `.env*` 不能有 `R2_*`**（有就中止，不碰資料庫）。平常目錄的 `.env.local` 有 R2，所以一律在另一個 worktree 跑
- 只准 `DATABASE_URL` 的主機名稱等於 `E2E_RESET_DB_HOST`：沒設、不相符、`NODE_ENV=production` 都中止，不碰資料庫。**`DATABASE_URL` 只准 Neon 的 dev branch**，腳本會把它指的資料庫整個砍掉重建（3100 的登入也會失效）

**第一次**：在平常目錄建 `.env.e2e.local`（不進 git），只要一行，填 dev branch 的主機名稱（`DATABASE_URL` 裡 `@` 後面、第一個 `:` 或 `/` 前面那段）：

```bash
echo 'E2E_RESET_DB_HOST=<dev branch 的主機名稱>' > /Users/marsen/Repo/Marsen/Marsen.Learn.English/.env.e2e.local
```

**每次跑**：另開一個 worktree 跑（平常目錄的 3100 不用關；同一個目錄不能有兩個 `next dev`）。把 `origin/<要測的分支>` 換成要測的分支：

```bash
git -C /Users/marsen/Repo/Marsen/Marsen.Learn.English fetch origin
git -C /Users/marsen/Repo/Marsen/Marsen.Learn.English worktree add --detach /Users/marsen/Repo/Marsen/Marsen.Learn.English-e2e origin/<要測的分支>
cd /Users/marsen/Repo/Marsen/Marsen.Learn.English-e2e && pnpm install && pnpm e2e:guest
# 用完（node_modules、.data/、.next/、e2e/.output/ 是不進 git 的檔案，會一起刪）
git -C /Users/marsen/Repo/Marsen/Marsen.Learn.English worktree remove /Users/marsen/Repo/Marsen/Marsen.Learn.English-e2e
```

worktree 已經在了就不用 `add`，改成 `git -C /Users/marsen/Repo/Marsen/Marsen.Learn.English-e2e checkout --detach origin/<要測的分支>`。worktree 裡自己有 `.env.local` 時用它的；裡面不能有沒註解的 `R2_*`，有就刪掉那個 `.env.local`（設定改從平常目錄讀）。

會中止、不碰資料庫的情況（結束碼 1，訊息寫原因和怎麼處理）：上面的設定不對；執行目錄自己的 `.env*` 有 `R2_*`；port 3378 已經有程序在 listen（只綁 `127.0.0.1` 或只綁 `::`/`::1` 的也算，用 `lsof -nP -iTCP:3378 -sTCP:LISTEN` 找）；這個目錄已經有別的 `next dev`（訊息會寫 pid）。

看結果：

- 最後的「路人主線摘要」：桌面、375px 各一行 ✓ 就是通過，結束碼 0。失敗時寫出哪一步、桌面或 375px，結束碼 1
- 截圖：`e2e/.output/<desktop|mobile-375>/01～05-*.png`（每次開跑先清掉；不進 git）。失敗當下的截圖在 `e2e/.output/test-results/`
- 資料：只有管理員 `admin@marsen.me` 和一份公開考卷 `s1-sample-0001`（`tests/fixtures/set.sample.json`，錄音用首頁範例的）。主線填 7 對 3 錯，成績要是 7/10

照做會出現、不用理的提示：

- `[e2e] 設定：…`、`[e2e] 覆蓋：…`：讀了哪兩個檔（只印路徑）。寫「找不到」時接著會中止說缺哪個設定
- dotenv 的 `◇ injected env (N) from .env.local // tip: …`（tip 的內容每次不一樣）
- drizzle-kit 的 `Warning  '@neondatabase/serverless' can only connect to remote Neon/Vercel Postgres/Supabase instances through a websocket`
- `pnpm install` 的 `Ignored build scripts: @parcel/watcher, @swc/core, esbuild…`
- 第一次跑時 Playwright 下載 Chromium（Chrome Headless Shell、FFmpeg）的進度條
- `next dev` 印到 stderr 的 `⚠ Warning: Next.js inferred your workspace root, but it may not be correct. We detected multiple lockfiles and selected the directory of …/pnpm-workspace.yaml as the root directory. …`（checkout 放在平常目錄底下時才出現，例如 `.claude/worktrees/` 裡）

不進 `pnpm test`、不進 CI。只裝瀏覽器：`pnpm e2e:install`。設計：`docs/378-…/designs/design-guest-e2e.md`

## 接上 Neon 與 Resend（上線前）

1. Neon 建專案，把連線網址填進 `.env.local` 的 `DATABASE_URL`
2. `pnpm db:migrate` 建表，`pnpm db:seed` 建立 admin@marsen.me（管理員＋老師）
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
