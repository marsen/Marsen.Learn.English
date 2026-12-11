# Design: SEO 與網址帶語言

**來源**：marsen/Marsen.Backlog#360 留言「範圍調整（2026-12-11，Marsen 定案）」（判級 `build`：不寫 spec，用 issue 的驗收條件）

| AC | 內容 |
|---|---|
| AC-1 | 拿掉全站 noindex：首頁、/exam、公開考卷頁可收錄；後台、登入、成績、考試紀錄、工作室維持 noindex |
| AC-2 | `robots.txt`、`sitemap.xml`，網址用 `SITE_URL` |
| AC-3 | 可收錄的頁面有 Open Graph（標題、說明，依語言）＋基本 Twitter card；不做分享圖 |
| AC-4 | canonical |
| AC-5 | 中英文都能被收錄：網址帶語言、hreflang＋x-default；沒帶語言的舊網址照樣能用（導到帶語言的網址），語言切換留在同一頁、記住 cookie |
| AC-6 | 日、韓文不做；之後加語言＝加 locale＋翻譯檔 |

## 內容

### 網址長相

- 每一頁都帶語言：`/zh-TW/…`、`/en/…`。段落名稱就是 `LOCALES`（也是翻譯檔檔名、合法的 hreflang）
- **兩種語言都帶前綴，預設語言也帶**。沒帶語言的網址（`/`、`/exam`…）是「幫你選語言」的入口：cookie → 瀏覽器語言 → 英文，然後 307 導到帶語言的網址（每個人導去的地方不同，所以不用 308；回應加 `Vary: Cookie, Accept-Language`）。x-default 就指向這個入口
  - 不選「預設語言不帶前綴」：那樣 `/exam` 對搜尋引擎是英文、對中文使用者卻要轉去中文，同一個網址兩種意思
- 不帶語言的只有：錄音、工作室錄音片段這些 route handler（`/exam/<id>/audio`、`/admin/sets/<id>/audio`、`/admin/sets/<id>/edit/audio`、`/admin/sets/<id>/edit/takes/…`）、`/robots.txt`、`/sitemap.xml`、`public/` 的檔案、`/_next`
- 舊網址（書籤、舊連結、登入信沒有連結）一律被 proxy 導到帶語言的網址，路徑、查詢字串保留

### 路由結構

```
src/proxy.ts                 沒帶語言 → 導向；帶語言 → 交給 next-intl middleware（設定請求的語言）
src/app/layout.tsx           root：<html>、LocaleProvider（不搬，not-found／global-error 照舊用它）
src/app/[locale]/layout.tsx  檢查語言合法，不合法 404
src/app/[locale]/…           所有頁面（原本 src/app/ 底下的 page、layout、error 整包搬進來）
src/app/exam|admin/…/route.ts  route handler 留在原位，網址不變
src/app/robots.ts、sitemap.ts  metadata route，動態產生（SITE_URL 在執行時才有，建置時是佔位值）
```

- proxy 自己決定「沒帶語言」怎麼導（沿用 `resolveLocale`：簡體中文也導繁中），帶語言的請求才交給 next-intl 的 middleware，讓伺服器端（頁面、Server Action）的 `getLocale()` 拿到網址上的語言。next-intl 那邊關掉語言偵測、cookie、Link header（`localeDetection: false`、`localeCookie: false`、`alternateLinks: false`），只做「標記這個請求的語言」
- 要跳過的 route handler 列在 `src/app/lib/localeProxy.ts`，測試掃 `src/app` 底下每個 `route.ts`，確認 proxy 都不碰；`[locale]` 底下不能有 `route.ts`

### 語言從哪來

- **網址是唯一來源**。伺服器端：next-intl 從 proxy 標的語言拿；瀏覽器端：`LocaleProvider` 從目前網址的第一段拿（沒有才用伺服器給的 `initialLocale`）
- cookie 只記「使用者手動選過的語言」，只在語言切換時寫；從搜尋結果點進 `/en/…` 不會改掉 cookie
- `FixedLocale`（考試介面固定英文）只換翻譯，不影響連結用的語言（連結看網址的語言）

### 語言切換

- 照 Next 官方範例：`window.history.replaceState` 把網址換成另一種語言（同一頁、查詢字串和 `#` 保留），Next 的 `usePathname` 跟著變，`LocaleProvider` 跟著換翻譯；寫 cookie
- 不回伺服器、不重新產生頁面：考到一半切換，作答狀態不會不見（跟原本的設計一樣）
- 有翻譯文字的元件一律是瀏覽器端元件的規則不變（`i18nRules.test.ts` 照舊擋）

### 站內連結與導向

- 瀏覽器端：`LocaleLink`（包 `next/link`）和 `useLocalePath()`，用網址的語言把 `/exam` 變成 `/en/exam`；`#…`、`mailto:`、外部網址不動。`ButtonLink`、`Page` 的返回連結、側邊欄、各元件原本寫死的 `<a href="/…">` 都改用它
- 伺服器端（頁面、Server Action、`requireAccount`）：`localePath(path)`（`infrastructure/i18n/localePath.ts`）用這個請求的語言加前綴，再 `redirect`
- 轉換規則是 domain 的純函式（`domain/i18n/localePath.ts`）：`localeOfPath`、`stripLocale`、`withLocale`（已有語言前綴就換掉，不會疊兩層）
- `revalidatePath` 改成每種語言各呼叫一次（`app/lib/revalidate.ts`）

### 登入導回（`redirect` 參數）

- 守門的頁面照舊帶不含語言的路徑（`/login?redirect=/admin/sets`），登入頁本身在 `/<語言>/login`
- 登入成功：`safeRedirectPath` 驗過（規則不變），再用 `withLocale` 加上目前語言；舊連結帶了別的語言前綴也會換成目前語言
- `safeRedirectPath` 判斷「是不是登入頁」時先拿掉語言前綴，`/en/login` 也擋（不然登入完又回登入頁）
- open redirect：`withLocale` 只處理以單一 `/` 開頭的站內路徑，加前綴後一定還是 `/<語言>/…`；驗證仍在 `safeRedirectPath`，順序是先驗再加前綴

### 收錄規則

| 頁面 | robots | canonical／hreflang／OG |
|---|---|---|
| 首頁 `/<語言>` | index | ✅ |
| 考卷清單 `/<語言>/exam` | index | ✅ |
| 考卷頁 `/<語言>/exam/<id>` | index | ✅（標題帶考卷名稱） |
| 登入、成績、考試紀錄、後台、工作室、錯誤頁 | noindex（各頁明寫） | — |

- 考卷頁一律 index：搜尋引擎是路人，只看得到唯一的公開考卷；其他考卷路人會被導去登入（登入頁 noindex）、不存在的是錯誤頁（noindex）
- root layout 不再有 `robots`；測試掃 `src/app/[locale]` 每個 `page.tsx`：不在可收錄清單的都要明寫 `index: false`，新頁面忘了會被擋
- 中繼資料由 `app/lib/seo.ts` 的純函式 `seoMetadata()` 組：canonical＝這個語言自己的網址，`languages` 每種語言一筆＋`x-default`（沒帶語言的網址），openGraph（title、description、url、siteName、locale、alternateLocale、type=website）、twitter（summary）。翻譯文字在各頁 `generateMetadata` 用 `getTranslations({ locale })` 取，傳進去（規則：`getTranslations` 只能在 `generateMetadata`）
- root layout 給 `metadataBase`＝`SITE_URL`，預設標題改成品牌名（翻譯檔 `common.brand`）

### robots.txt、sitemap.xml

- `robots.txt`：全部允許；擋 `/*/admin`、`/admin/`（route handler）、`/exam/*/audio`；附 sitemap 網址
- `sitemap.xml`：首頁、考卷清單、公開考卷（有設定才列，`getTrialExam` 一次查詢），每個網址每種語言一筆，附 `alternates.languages`（含 x-default）
- 兩個都 `dynamic = "force-dynamic"`：建置時 `SITE_URL` 是佔位值（Dockerfile），不能在建置時產生

### 不改的

- `SITE_URL` 本來就有（env.ts，Zod 驗證），不加新的環境變數
- 登入信沒有連結，只有登入碼，不用改
- 考試介面固定英文（#341）照舊

## 任務

- [x] T0：合併 main（#53、#60、#62），解衝突
  - 影響：`messages/*.json`
  - 驗證：JSON 合法、`pnpm test`
  - 對應：—（前置）
- [x] T1：domain 語言路徑函式（`localeOfPath`、`stripLocale`、`withLocale`）＋測試；`safeRedirectPath` 拿掉語言前綴再擋登入頁
  - 影響：`src/domain/i18n/localePath.ts`、`src/domain/auth/safeRedirect.ts`
  - 驗證：`pnpm test src/domain`
  - 對應：AC-5、AC-6
- [x] T2：proxy：沒帶語言導向、帶語言交給 next-intl、route handler 跳過；跳過清單測試
  - 影響：`src/proxy.ts`、`src/app/lib/localeProxy.ts`、`src/infrastructure/i18n/request.ts`
  - 驗證：`pnpm test`（導向邏輯、route.ts 掃描）；build 看到 Proxy
  - 對應：AC-5
- [x] T3：頁面搬進 `src/app/[locale]/`，加 `[locale]/layout.tsx`；root layout 改 `metadataBase`、預設標題；調整掃路徑的測試（adminGuards、errorBoundaries）
  - 影響：`src/app/**`
  - 驗證：`pnpm build` 路由表、`pnpm test`
  - 對應：AC-5
- [x] T4：語言切換改網址（replaceState）、語言從網址來；`LocaleLink`／`useLocalePath`；所有站內連結、側邊欄改用
  - 影響：`LocaleProvider.tsx`、`LanguageSwitcher.tsx`、`ui/Button.tsx`、`ui/Page.tsx`、shell、landing、dashboard、exam、admin 元件
  - 驗證：元件測試；`grep 'href="/'` 只剩 `LocaleLink`
  - 對應：AC-5
- [x] T5：伺服器端導向帶語言（頁面、Server Action、`requireAccount`、工作室 gate、登入導回）；`revalidatePath` 每種語言各一次
  - 影響：`src/app/actions/*`、`src/app/[locale]/**/page.tsx`、`infrastructure/auth/currentAccount.ts`、`infrastructure/i18n/localePath.ts`、`app/lib/revalidate.ts`
  - 驗證：`pnpm test`；`grep 'redirect("/'` 都經過 `localePath`
  - 對應：AC-5
- [x] T6：中繼資料：`seoMetadata()`＋測試；首頁、考卷清單、考卷頁用它（考卷頁標題帶名稱，`DocumentTitle` 支援參數）；拿掉 root 的 noindex；noindex 掃描測試；翻譯檔加 description
  - 影響：`src/app/lib/seo.ts`、三個可收錄頁、`layout.tsx`、`messages/*.json`、`DocumentTitle.tsx`
  - 驗證：`pnpm test`；`next start` 用 curl 看 `<head>`
  - 對應：AC-1、AC-3、AC-4、AC-5
- [x] T7：`robots.ts`、`sitemap.ts`＋測試
  - 影響：`src/app/robots.ts`、`src/app/sitemap.ts`、`src/app/lib/seo.ts`
  - 驗證：`pnpm test`；curl `/robots.txt`、`/sitemap.xml`
  - 對應：AC-2、AC-5
- [x] T8：文件：CLAUDE.md 多語系段落、deploy 文件「上線必作事項」（SITE_URL 要是正式網域、Search Console）
  - 影響：`CLAUDE.md`、`docs/deploy-cloud-run.md`
  - 驗證：讀過
  - 對應：AC-2、AC-5、AC-6
- [x] T9：lint、test、build、review
  - 影響：`docs/360-…/reviews/review-20261211-02.md`
  - 驗證：`pnpm lint && pnpm test && pnpm build`
  - 對應：全部

### 產出前對照

- 未被任務負責的 AC：無（AC-6 日韓不做，由 T1「加語言只要加 LOCALES＋翻譯檔」和 T8 文件負責）
- 對不到 AC 的任務：T0（前置，合併 main）；T9（驗收）

## 自己做的決定（交辦團隊，不停下來問）

1. 網址段落用 `zh-TW`、`en`，兩種都帶前綴；沒帶語言的網址 307 導向、當 x-default（理由見「網址長相」）
2. 語言切換用 replaceState、不回伺服器：保住考到一半的狀態，也是 Next 文件的做法
3. cookie 只在手動切換時寫，看了別的語言的網址不改 cookie
4. 考卷頁一律 index（路人只看得到公開考卷）；sitemap 列公開考卷，一次查詢
5. robots.txt 擋後台和錄音；成績頁不擋，讓搜尋引擎看得到 noindex
6. root layout 預設標題順手改成品牌名（上一輪 review 的建議）
7. `resolveLocale` 看瀏覽器語言時，中文以外改成比對主要語言（en-US → en），之後加 ja、ko 不用改它（AC-6）
8. 整頁換頁的連結（網站頂列、側邊欄、原本寫 `<a>` 的地方）維持 `<a>`（`LocaleAnchor`），不改成 client 換頁：考試中的離開提醒靠 beforeunload

## 待釐清

- （無）
