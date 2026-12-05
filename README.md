# Marsen.Learn.English

雅思聽力練習網站（Next.js + TypeScript，架構同 Becca.Surf.App）。規範見 `CLAUDE.md`。

## 本機跑起來

```bash
pnpm install
cp .env.example .env.local   # 填 DATABASE_URL（開發用的 Neon dev branch）、AUTH_SECRET（說明在檔案裡）
pnpm dev                     # http://localhost:3100/login
```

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

## 舊版

改寫前的頁面已刪除，在 git 歷史的 commit `dad7a51`（`legacy/` 資料夾）。
