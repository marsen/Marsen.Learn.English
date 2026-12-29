@AGENTS.md

# Marsen.Learn.English — 專案脈絡

雅思聽力練習網站：管理員上傳題組 → 老師審稿 → 學生（或路人）考試 → 自動批改 → 考試紀錄。
題組由 `generator/` 產生（set.json + audio.mp3）。操作說明（本機跑起來、generator、工作室、舊版）在 `README.md`。

## 架構（照 Becca.Surf.App）

Clean Architecture（Monolith，全在 Next.js 內）：`app（路由／Server Action，薄）→ presentation → application → domain ← infrastructure`

- `src/domain`：純資料、規則、Repository port
- `src/application`：use case（一個類別一件事，constructor 注入 port，回傳 `{ ok, ... }`）
- `src/infrastructure`：env、DB（Neon + Drizzle）、auth（jose session）、寄信（Resend）、DI
- `src/presentation`：React 元件；Server Action 由頁面用 props 傳進來
- `src/app`：路由、Server Action、組裝各層；頁面放在 `src/app/[locale]/`（網址帶語言）

## 權限

- 角色 `admin`／`teacher`／`student`，一個帳號可多個角色，功能取聯集；路人不是角色，見 `GUEST_PERMISSIONS`
- 角色 → 功能對照表只在 `src/domain/account/permission.ts`，改權限只改這裡並更新測試
- 頁面用 `requirePermission(...)`（`infrastructure/auth/currentAccount.ts`）守門
- 能不能考另看**擁有**（#370）：`canTake(roles, set, holds)`（`domain/examSet/access.ts`）。學生要擁有（`exam_set_holdings`），擁有只從發放規則來（`domain/collection/grantRule.ts`：註冊送、每週送、第一次交完整考卷全對送，#381；邀請朋友雙方各 1 份，#354），老師不用擁有就能考所有上架的（合格＋待審，`takeAllExams`，#377）
- 路由 → 功能 → 角色對照表：`docs/feature-map.md`（由測試產生，改了頁面守門或權限跑 `pnpm feature-map` 重產，再補「主要操作」一欄）

## 有檢查擋住的規則（寫錯 `pnpm lint`／`pnpm test` 會失敗）

- 分層方向、domain 不 import 外部套件：`eslint.config.mjs`（`layers`、`domainPure`）
- `process.env` 只在 `src/infrastructure/config/env.ts` 讀（Zod fail-fast、不在 code 寫預設值）：`eslint.config.mjs`（`envOnlyInConfig`）
- 站內連結、`redirect`、`revalidatePath` 帶語言：`eslint.config.mjs`（`localeLinks`），做法見 `docs/i18n.md`
- 顏色只用 `globals.css` 的 token，不寫死；共用元件（`presentation/components/ui/`）的 `className` 只放排版，顏色、字級用元件參數，沒有就加一個：`presentation/lib/styleRules.test.ts`
- migration 刪欄位、改名、刪資料表要分兩次上線並註記：`infrastructure/db/migrations.test.ts`，規則見 `docs/deploy-cloud-run.md`「migration 的規則」
- 有翻譯文字的元件是 `"use client"`，伺服器端只有 `generateMetadata` 用 `getTranslations`：`presentation/lib/i18nRules.test.ts`
- 翻譯檔每種語言 key 一樣：`presentation/lib/messages.test.ts`；不收錄的頁面寫 noindex：`app/lib/seo.test.ts`；route handler 不帶語言：`app/lib/localeProxy.test.ts`

## 開發規範

- **分支**：禁止直接 commit `main`，走 `feat|fix|docs|refactor|chore/<短名>`；Conventional Commits
- **main**：沒有 Marsen 同意，不得 commit、合併或推送到 `main`
- **交給團隊**：照 `Marsen.AI.Claude.Plugins/plugins/marsen-flow/team` 的角色分工（`roles/`、`lineup.md`）：兩位主管用不同模型各自判斷、工人實作、每次新開一個審查者只查成品（審查者和工人不得是同一個執行者）。本機模式（#278）也一樣，只是不開雲端工作階段。要省略任何角色，先問 Marsen
- **驗收**：`pnpm lint` + `pnpm test` + `pnpm build` 都要過；改 generator 另跑 `cd generator && uv run ruff check . && uv run pytest -q`
- **測試**：Vitest，測試檔跟原始碼放一起（`*.test.ts`），描述用中文；domain／application 必測
- **格式**：Prettier（`pnpm format`）
- **註解**：預設不寫。只寫程式看不出來的「為什麼」（奇怪的寫法、外部限制、踩過的坑）；不重述程式在做什麼，不抄畫面文字。舊註解改到那段時順手刪
- **UI**：目前是暫用樣式，之後會整體改
- **多語系**：所有文字一律放翻譯檔（管理員才看得到的也一樣）、後端只回錯誤代碼、共用的詞放 `common`／`roles`／`examSet`；細節見 `docs/i18n.md`
- 溝通語言：中文
- 回覆規則：
  - 直接給結果，不要前言、不要總結
  - 使用工具後，只回報結果，不描述過程
  - 除非使用者主動問，否則不解釋在做什麼
  - 程式碼和資料維持完整精確，只壓縮自然語言

## 團隊在 Marsen 目錄的規則

Marsen 自己的目錄（`~/Repo/Marsen/Marsen.Learn.English`）跑的 3100 和團隊共用登入：

- 不要登出，不要按「送出審核」「確定交卷」，不要刪題組。要驗證就開別的 port，或只做唯讀操作
- 不要在他的目錄 build（會打壞 dev server），他要求時才 pull；團隊的工作在 worktree 做
- 本機只連開發用的資料庫（Neon dev branch），不要連正式資料庫
- 工作室在 worktree 測試時，`STUDIO_QG_RESULTS` 指到複製出來的資料夾，不要指到 Marsen 的正式資料夾
