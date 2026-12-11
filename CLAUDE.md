@AGENTS.md

# Marsen.Learn.English — 專案脈絡

雅思聽力練習網站：管理員上傳題組 → 老師審稿 → 學生（或路人）考試 → 自動批改 → 考試紀錄。
題組由 `generator/` 產生（set.json + audio.mp3）。

## 架構（照 Becca.Surf.App）

Clean Architecture（Monolith，全在 Next.js 內）。依賴方向：

```
app（路由／Server Action，薄）→ presentation → application → domain ← infrastructure
```

- `src/domain`：純資料、規則、Repository port。**不能 import 任何外部套件**（lint 會擋）
- `src/application`：use case（一個類別一件事，constructor 注入 port，回傳 `{ ok, ... }`）
- `src/infrastructure`：env、DB（Neon + Drizzle）、auth（jose session）、寄信（Resend）、DI
- `src/presentation`：React 元件。可用 application 的結果型別；不 import app 或 infrastructure，Server Action 由頁面用 props 傳進來
- `src/app`：路由、Server Action、組裝各層

分層方向由 `eslint-plugin-boundaries` 強制（`eslint.config.mjs`），寫錯方向 `pnpm lint` 會失敗。

## 權限

- 角色：`admin`（管理員）、`teacher`（老師）、`student`（學生）；一個帳號可有多個角色，功能取聯集
- 路人（沒登入）不是角色，見 `GUEST_PERMISSIONS`
- 角色 → 功能對照表只在 `src/domain/account/permission.ts`，改權限只改這裡並更新測試
- 頁面用 `requirePermission(...)`（`infrastructure/auth/currentAccount.ts`）守門

## 開發規範

- **分支**：禁止直接 commit `main`，走 `feat|fix|docs|refactor|chore/<短名>`；Conventional Commits
- **main**：沒有 Marsen 同意，不得 commit、合併或推送到 `main`
- **驗收**：`pnpm lint` + `pnpm test` + `pnpm build` 都要過
- **環境變數**：集中 `src/infrastructure/config/env.ts`、Zod fail-fast、不在 code 寫預設值
- **migration**：自動部署會先跑 migration 再上線，所以 migration 要讓舊版程式還能用（刪欄位、改名分兩次上線，見 `docs/deploy-cloud-run.md`）
- **測試**：Vitest，測試檔跟原始碼放一起（`*.test.ts`），描述用中文；domain／application 必測
- **格式**：Prettier（`pnpm format`）
- **UI**：顏色、字型只用 `globals.css` 的 token（`primary`、`muted`…），不寫死顏色；目前是暫用樣式，之後會整體改
  - 用共用元件（`presentation/components/ui/`）時，`className` 只放排版（間距、對齊、寬度），顏色、字級用元件參數（`variant`、`size`）；沒有合適的參數就加一個。原因：同一種屬性有兩個 Tailwind class 時，生效的是 CSS 裡排後面的，不是 className 裡寫後面的
- 溝通語言：中文
- 回覆規則：
  - 直接給結果，不要前言、不要總結
  - 使用工具後，只回報結果，不描述過程
  - 除非使用者主動問，否則不解釋在做什麼
  - 程式碼和資料維持完整精確，只壓縮自然語言

## 多語系

- 套件 next-intl，**網址帶語言**（#360，設計：`docs/360-…/designs/design-seo-locale-routing.md`）：每一頁都是 `/zh-TW/…`、`/en/…`，頁面放在 `src/app/[locale]/`
  - 沒帶語言的網址（`/`、舊書籤）由 `src/proxy.ts` 依 cookie（使用者手動切換過）→ 瀏覽器語言 → 英文，307 導到帶語言的網址（規則在 `app/lib/localeProxy.ts`）
  - 不帶語言的只有 route handler（錄音、工作室錄音片段）、`robots.txt`、`sitemap.xml`、`public/`；新增 `route.ts` 放在 `[locale]` 外面，並加進 `localeProxy.ts` 的 `UNLOCALIZED_PATHS`（測試會擋）
  - 站內連結：瀏覽器端用 `LocaleLink`（client 換頁）或 `LocaleAnchor`（整頁換頁，網站頂列、側邊欄用，考試中的離開提醒才擋得到），`ButtonLink` 已經包好；寫 `href="/exam"` 不帶語言，元件會補。伺服器端導向用 `redirect(await localePath("/exam"))`，`revalidatePath` 改用 `revalidateLocalized`
  - 語言從網址來；cookie 只記手動選的語言，只在切換時寫
- **切換在瀏覽器完成**（`presentation/components/LocaleProvider.tsx`）：`history.replaceState` 把網址換成另一種語言、寫 cookie，不回伺服器、不重新產生頁面（考到一半切換也不會丟作答）。所有語言的翻譯檔一開始就一起送到瀏覽器
- 加語言（日、韓）：`domain/i18n/locale.ts` 的 `LOCALES` 加一個、`messages/` 加一份翻譯檔；網址、hreflang、sitemap 自動跟著有
- **有翻譯文字的元件一律是瀏覽器端元件（`"use client"`）**，資料由頁面（伺服器端）查好用 props 傳進去；頁面裡要放一句翻譯就用 `<Msg id="…" />`。伺服器端只有 `generateMetadata` 可以用 `getTranslations`，其他地方用了測試會擋（`presentation/lib/i18nRules.test.ts`）
- 頁籤標題：`generateMetadata` 給第一次載入，頁面再放 `<DocumentTitle id="…" />` 讓切換時跟著變
- 搜尋引擎（#360）：可收錄的只有首頁、考卷清單、考卷頁（`app/lib/seo.ts` 的 `INDEXABLE_PAGES`），用 `seoMetadata()` 給 canonical、hreflang、Open Graph；其他頁面一律在 `generateMetadata` 寫 `robots: { index: false }`（測試會掃）。`robots.txt`、`sitemap.xml` 在 `src/app/robots.ts`、`sitemap.ts`，網址用 `SITE_URL`
- 翻譯檔 `messages/<語言>.json`，每種語言的 key 要一樣（有測試檢查）
- 所有文字一律放翻譯檔，管理員才看得到的也一樣（Marsen 自己切換語言使用）
- 後端只回錯誤代碼，文字在翻譯檔 `errors.*`
- 共用的詞（按鈕、角色、題組狀態、陷阱類型…）放 `common`、`roles`、`examSet`，不要每頁各寫一份

## 本機開發

開發伺服器固定用 **3100** port（`pnpm dev`），避免跟其他專案（Arsenal、Becca 用 3000）撞在一起；`SITE_URL` 也設成 3100。

Marsen 自己的目錄（`~/Repo/Marsen/Marsen.Learn.English`）跑的 3100 和團隊共用登入。團隊要遵守兩件事：

- 不要登出，不要按「送出審核」「確定交卷」，不要刪題組。要驗證就開別的 port，或只做唯讀操作
- 不要在他的目錄 build（會打壞 dev server），他要求時才 pull；團隊的工作在 worktree 做

一定要有資料庫：`DATABASE_URL` 沒設定就啟動失敗（本機和正式環境都一樣，不再有記憶體資料模式）。
本機連開發用的資料庫（Neon 的 dev branch），不要連正式資料庫；第一次用 `pnpm db:migrate`、`pnpm db:seed` 建好資料表和 admin@marsen.me。
錄音沒設定 R2 時要設 `AUDIO_LOCAL_DIR`。沒設 `RESEND_API_KEY` 時登入碼直接顯示在登入頁。
記憶體版 repository（`infrastructure/persistence/inMemory*`）只給測試用。

## generator/（出題工具，Python/uv）

原本的 Question.Generator repo，用 `git subtree` 併進來，歷史保留。說明在 `generator/README.md`。

- 指令一律 `cd generator && uv run …`
- 驗收：`cd generator && uv run ruff check . && uv run pytest -q`；husky 只跑 vitest，pytest 靠 GitHub Actions（`.github/workflows/python.yml`）
- `pnpm format` 不碰 generator
- 本機大檔（results、kokoro models、mixed 的 .venv；錄音片段 #330 起在 results 的題組資料夾裡）不進 git，放在 Marsen 目錄的 `generator/` 底下；worktree 用 `QG_RESULTS`、`QG_MIXED_PYTHON` 或 symlink 指回那裡。原本的 Question.Generator 資料夾已不再使用

## 工作室（Sets 頁的「修改」，#291）

入口只有 Sets 頁：本機才多一欄「修改」，進 `/admin/sets/<編號>/edit` 審題、逐片聽錄音、重錄、選版、打包，背後呼叫 `generator/` 的指令（設計：`generator/docs/291-…/designs/studio.md`）。

- `.env.local` 設 `STUDIO_QG_RESULTS=<results 資料夾>` 才有；正式環境（`NODE_ENV=production`）設了也不開
- 要能執行 `uv`；重錄要 `generator/speech/mixed/.venv`（worktree 裡 symlink 回 Marsen 目錄的 `generator/`）；錄好的片段在題組資料夾（#330），跟著 `STUDIO_QG_RESULTS` 走
- Sets 頁勾選題組可「匯出到資料夾」（#328）：已打包、是最新的才匯出（有一套不是就整批不匯出），複製到 `STUDIO_EXPORT_DIR/qg-upload-<時間>/<編號>/`，macOS 會打開 Finder，再到正式站上傳頁選這個資料夾。沒設 `STUDIO_EXPORT_DIR` 按了會提示；團隊測試時指到 scratchpad，不要指到 Marsen 的 Downloads
- 只有管理員（`useStudio`）；工作室的按鈕會改出題資料夾：在團隊的 worktree 測試時，指到複製出來的資料夾，不要指到 Marsen 的正式資料夾

## 舊版

改寫前的純 JS 版本（候補頁 /listening、/fluency、舊 /exam、review/、api/、意見回饋表單）已刪除，要參考時從 git 歷史拿：最後還在的 commit 是 `dad7a51`（`git show dad7a51:legacy/<路徑>`）。
