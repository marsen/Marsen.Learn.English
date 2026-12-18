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

```bash
pnpm e2e:guest
```

一行跑完：（第一次）把 Chromium 裝進 `node_modules` → 檢查連線是 dev → **清空資料庫**、migration、seed → 在 **3378** 起網站 → 桌面與 375px 各跑一遍「考卷清單 → 開考 → 作答 → 交卷 → 成績頁」→ 印摘要 → 關掉網站（失敗也會關）。

- **只准連 Neon 的 dev branch**：會把 `DATABASE_URL` 指的資料庫整個砍掉重建（3100 的登入也會失效）
- 前置條件（`.env.local`）：
  - `E2E_RESET_DB_HOST` 填 dev branch 的主機名稱（`DATABASE_URL` 裡 `@` 後面、`/` 前面那段）。跟 `DATABASE_URL` 的主機名稱完全相同才會跑；沒設、不相符、`NODE_ENV=production`、有 `R2_*` 設定都會中止，不碰資料庫
  - `AUDIO_LOCAL_DIR` 要設（範例考卷的錄音複製到這裡）
  - 3378 不能被佔用（被佔用就直接失敗，不會拿別的網站來測）
- 資料：只有管理員 `admin@marsen.me` 和一份公開考卷 `s1-sample-0001`（`tests/fixtures/set.sample.json`，錄音用首頁範例的）。主線填 7 對 3 錯，成績要是 7/10
- 截圖：`e2e/.output/<desktop|mobile-375>/01～05-*.png`（每次開跑先清掉；不進 git）。失敗當下的截圖在 `e2e/.output/test-results/`
- 摘要：每個尺寸一行通過／失敗；失敗時寫出哪一步、桌面或 375px。結束碼全過 0、否則 1
- 不進 `pnpm test`、不進 CI。只裝瀏覽器：`pnpm e2e:install`
- 設計：`docs/378-…/designs/design-guest-e2e.md`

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
