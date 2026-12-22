# Design: 用 Google 登入

**來源**：marsen/Marsen.Backlog#386（判級 `build`，不寫 spec；範圍是 Marsen 2026-12-22 定案的點 1～5）。登入後回原頁見 #343，路人作答認領見 #344，邀請朋友是 #354（另一個分支，還沒合併）。

## 0. 一句話

登入頁和成績頁多一顆「用 Google 繼續」，跟 email 登入碼走同一個註冊入口、同一段登入後流程。用已有的 `jose` 自己做 OIDC 授權碼流程，不加套件、不加資料表、不存 Google 的 `sub`。

不做：Apple、帳號密碼、連結／解除 Google 帳號、One Tap、頭像姓名、Google 註冊限流、隱私權頁、「多家供應商」框架。

## 1. 流程

```
登入頁／成績頁 ── form action ──▶ startGoogleLoginAction（app/actions/googleLogin.ts）
                                    驗 redirect、產生 state／nonce／verifier、寫一次性 cookie
                                    └▶ accounts.google.com（選帳號）
Google ── 303/302 ──▶ GET /auth/google/callback?code&state（app/auth/google/callback/route.ts）
   takeGoogleFlow(state)   取出並刪掉 cookie，驗簽、驗 state
   LoginWithGoogle         code 換 id_token → 驗證 → email_verified → SignInByEmail
   completeLogin           設 session → 認領路人作答 → 結算 → 選去處
   └▶ 303 到 SITE_URL/<語言>/<去處>
```

共用的兩塊（登入碼和 Google 都走）：

| 模組 | 做什麼 |
|---|---|
| `application/auth/signInByEmail.ts` | **唯一的註冊入口**：驗過的 email → 找帳號，沒有才建立並加學生角色，回 `{ accountId, isNew }`。註冊送看學生帳號有沒有拿過，不用另外接 |
| `app/lib/completeLogin.ts` | **唯一的登入後流程**：設 session、認領、結算、選去處，回傳不帶語言的路徑 |

同一個新 email 同時登入兩次（例如兩個分頁）：`AccountRepository.createIfAbsent` 用 `ON CONFLICT DO NOTHING`，只有真的寫進去的那次 `isNew: true`。

## 2. 帳號規則

- `email_verified` 收 `true` 或字串 `"true"`（Google 文件兩種都出現過），其他一律算未驗證：不登入、不建帳號
- email 只去空白、轉小寫，不去 Gmail 的點或 `+`，跟登入碼一致
- email 有看得見的 ASCII 以外的字（含空白）就算沒有完成，而且在轉小寫**之前**檢查：U+212A（長得像 K）轉小寫會變成一般的 `k`，會登入到別人的帳號。登入碼不用，信會寄到正規化後的信箱
- 同 email 直接登入既有帳號，角色和紀錄不動（點 1）
- 取捨：Google 建議用 `sub` 當唯一識別，因為 email 可能換主人。這裡照點 1 用 email，跟登入碼「收得到這個信箱的信就是本人」同一個信任基礎。差別是：非 Gmail、非 Workspace 的信箱，Google 只在加入當時驗過；信箱後來換了主人，舊主人的 Google 帳號還登得進來。這是點 1 接受的風險

## 3. 資安決定

| 威脅 | 做法 | 位置 |
|---|---|---|
| CSRF／把別人的登入塞給你 | `state` 32 bytes 隨機，跟 httpOnly cookie 裡簽過的值比 | `googleLoginFlow.ts` |
| 授權碼被攔截 | PKCE S256，verifier 只在 cookie | 同上 |
| id_token 重放 | `nonce` 比對、`maxTokenAge` 10 分鐘、cookie 用一次就刪 | `googleOidc.ts` |
| 假的 id_token | JWKS 驗簽、只收 RS256、`iss`／`aud`／`azp`／`exp`／`iat` 都驗；必要欄位缺了就不過 | 同上 |
| 流程 cookie 被當成 session（同一把 `AUTH_SECRET`） | 流程 token 有 `aud: "google-login"`、不放 `sub`；驗的時候要求 `aud`。兩個方向都有測試 | `googleLoginFlow.test.ts` |
| Open redirect | `redirect` 進出各驗一次 `safeRedirectPath`；導向的主機一律是 `SITE_URL`，不看請求的 Host | action、`completeLogin`、callback |
| Session 固定 | 登入成功才簽新的 session 蓋掉舊的，沒有登入前就存在的 session id | `completeLogin.ts` |
| 端點被換掉 | Google 端點是程式常數，環境變數改不了；測試用建構子傳假的 | `googleOidc.ts` |
| code 經 Referer 外洩、回應被快取 | `Referrer-Policy: no-referrer`、`Cache-Control: no-store` | callback |
| log 洩漏 | 只寫階段、HTTP 狀態、認得的 Google 錯誤代碼、jose 的 `code` | — |

- cookie：`google_login_<state 前 12 字>`（平行分頁不互蓋）、httpOnly、正式環境 Secure、SameSite=Lax、Path 只有 callback、10 分鐘
- `access_token` 不取、不存；scope 只有 `openid email`
- 沒有額外限流：不寄信，碰不到 Resend 額度（點 2）

## 4. 失敗怎麼處理

| 狀況 | 結果 |
|---|---|
| 在 Google 按取消（`access_denied`） | 回 `/login`，不顯示訊息 |
| `email_verified` 不為真 | `/login?error=googleEmailUnverified` |
| state 不符、逾時、重整回呼網址、換 token 或驗簽失敗、連不上 Google、沒有 email | `/login?error=googleFailed` |
| 兩個變數都沒設 | callback 回 404，按鈕不出現 |

前三種都保留 `redirect` 和語言；連這次登入的 cookie 都沒有時無從得知，導到 `/login?error=googleFailed`，語言由 proxy 補。
資料庫連不上這類意外不接，照憲章 VIII 往外丟。

## 5. 畫面

- 按鈕在 `LoginForm` 第一步：錯誤訊息 → Google 鈕 →「或」→ email 表單；寄碼鈕改次要樣式。登入頁和成績頁兩個註冊框共用；第二步（輸入登入碼）沒有
- 品牌規範（developers.google.com/identity/branding-guidelines，淺色）：底 `#FFFFFF`、框 `#747775` 1px、字 `#1F1F1F`、原色 G 放在白底上。共用按鈕的 `secondary` 框太淺，不合規範，所以加一個 `google` 樣式和對應的顏色 token
- G 用官方現在的漸層版：原圖 `https://developers.google.com/static/identity/images/g-logo.png`，縮成 80×82 放 `presentation/components/google-g.png`，由元件 import（不放 `public/`，Dockerfile 沒有複製那個資料夾）。素材包的 SVG 用遮罩和濾鏡疊成，同一頁放兩份 id 會撞，所以用 PNG。滑過去只加陰影，底色保持白
- 字型用網站原本的（規範是 Google Sans，網站沒有載入，不為一顆按鈕多載字型）
- LINE、FB、IG 的 App 內建瀏覽器不顯示（Google 會擋，`disallowed_useragent`）：`domain/auth/embeddedBrowser.ts`，只影響顯示
- 沒設金鑰時 `google` 是 `undefined`，畫面、文案跟原本一樣

## 6. 跟 #354（邀請朋友）合併

後合併的一方處理：

1. `actions/auth.ts` 裡 `takeInviteCode()`＋`recordInvitation().execute(…)` 那段和兩個 import，搬進 `completeLogin`，放在**設 session 之後、認領作答之前**。登入碼和 Google 就都會記邀請、清 cookie；Google 失敗或取消不會走到 `completeLogin`，邀請 cookie 留著
2. 補測試：Google 新帳號會記邀請、任何人成功登入後清 cookie
3. `login.invite.description` 只提 email，有 Google 按鈕時要不要換文字，那時決定；邀請模式的登入頁確認看得到按鈕
4. 小衝突：`UNLOCALIZED_PATHS`（`localeProxy.ts`）、`src/app/lib/localeProxy.test.ts`、`login/page.tsx`、`LoginPage.tsx`、`docs/feature-map.md`、`docs/deploy-cloud-run.md`

## 7. 測試對照

| AC | 測試 |
|---|---|
| 1、2、3、5、11 | `LoginFormGoogle.test.tsx`、`LoginPage.test.tsx`；寬度和高度用無頭瀏覽器量 |
| 4 | `ResultNextSteps.test.tsx` |
| 6 | `embeddedBrowser.test.ts`、`googleStart.test.ts` |
| 7 | `env.test.ts`、`googleStart.test.ts`、callback `route.test.ts` |
| 8、9、10 | `signInByEmail.test.ts`、`loginWithGoogle.test.ts`、`accountRepository.pglite.test.ts`、`googleOidc.test.ts` |
| 12 | callback `route.test.ts`、`googleOidc.test.ts` |
| 13 | `completeLogin.test.ts`、callback `route.test.ts` |
| 14 | 合併 #354 時補（第 6 節） |
| 15 | `loginFlow.test.ts` 不改，照舊通過 |
| 17 | `googleOidc.test.ts`（真的起一個假的 OIDC 伺服器、真的驗簽）、`googleLoginFlow.test.ts` |
