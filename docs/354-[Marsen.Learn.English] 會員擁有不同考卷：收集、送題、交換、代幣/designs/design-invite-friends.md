# Design: 邀請朋友

**來源**：[story-01 分享連結](../stories/story-20261222-01.md)、[story-02 打開連結註冊](../stories/story-20261222-02.md)、[story-03 雙方拿到考卷](../stories/story-20261222-03.md)（#354，判級 `build`；review 加資安）。發放規則框架見 #370，出處見 #385，失敗隔離的做法見 #381。

## 1. 流程

```
/invite/<碼>（route handler，不帶語言）
  格式對 → 設 cookie invite_code；格式錯 → 清 cookie      ← 不查也不寫資料庫
  → 307 /<語言>/login?invite=1
/login：①已登入 → 照舊導走 ②cookie 的碼重查有效 → 邀請模式
        ③有 invite=1 但沒有有效的碼 → 「連結無效」 ④其他 → 原本的登入頁
驗證登入碼成功（verifyLoginCodeAction）
  設 session → 讀並刪 cookie → 記邀請（新帳號才記）→ 認領路人作答 → 導頁
看考卷（GrantHoldings.visit）
  查邀請紀錄 → 規則 invited／invite → grantRandom（冪等）
```

- `invite=1` 只影響顯示；記邀請只看 cookie
- `/invite` 不收 `next`／`redirect` 參數，導向的網址寫死

## 2. 資料（只新增，一次上線）

| 表 | 欄位 | 說明 |
|---|---|---|
| `invite_codes` | `code` PK、`account_id`、`created_at`、`revoked_at` | 部分唯一索引 `(account_id) WHERE revoked_at IS NULL`：一人一條有效的 |
| `invitations` | `invitee_id` PK、`inviter_id`（索引）、`code`、`created_at` | 一個人最多被邀請一次；`code` 不設外鍵，只當紀錄 |

帳號外鍵都是 cascade。同時產碼：`INSERT … ON CONFLICT DO NOTHING` 後再查一次，兩個分頁拿到同一條。

## 3. 邀請碼

- 12 字 base64url（72 bit 隨機），跟帳號、email 無關。它是要貼到群組的公開識別，不是憑證，所以明文存（要能再顯示給本人）；猜到只會把獎勵記給陌生人
- **有效**＝查得到、沒撤銷、主人現在有 `inviteFriends`（只有 student）。登入頁和記邀請共用 `ResolveInvite`
- 看 `/exam` 時才產生；沒有權限的不產生

## 4. cookie `invite_code`

值是碼本身；httpOnly、正式環境 secure、SameSite=Lax、path `/`、14 天。集中在 `infrastructure/auth/inviteCookie.ts`。
登入成功就刪，不看是不是新帳號、記錄成不成功；登入碼輸錯不刪。

## 5. 發放規則（`grantRule.ts`，visit 觸發，要有學生角色）

| 規則 | 給誰 | 冪等鍵 | 份數 |
|---|---|---|---|
| `invited` | 被邀請的人 | `invited` | 1 |
| `invite` | 邀請人 | `invite` | min(朋友數, `INVITE_GRANT_MAX`)，0 不給 |

順序：signup、weekly、perfect、invited、invite。池子空時鍵沒用掉，之後補（框架原有行為）。

## 6. 失敗隔離

`RecordInvitation` 自己接住例外、記 log、不往外丟：session 已經設好，記邀請失敗不能讓登入失敗（業務規則，同 #381 的 `rewardOnce`）。
登入頁查碼（`ResolveInvite.forDisplay`）也一樣隔離：查的時候出錯就照一般登入頁顯示，不說「連結無效」（並不知道），cookie 留著，之後查得到時註冊照樣算。`execute` 不接例外，由 `RecordInvitation` 自己隔離。`/exam` 產碼、發放時查邀請紀錄、找試考卷都不接，交給最終防線。

log 只有帳號 id（登入頁沒有）和錯誤訊息。Drizzle 的錯誤訊息會附上查詢參數（含碼），所以取最裡層的原因，再把碼換成 `[code]`（`errorReason.ts`，兩邊共用）。

## 7. 不做

獨立邀請頁、撤換連結的畫面、邀請清單和排行、總覽提示、通知信、email 別名合併、一次性信箱、IP 比對、池子不足時改文案。

## 任務

- [x] T1：domain：碼的格式、port、兩條規則、`inviteFriends`
  - 影響：`domain/invite/`、`domain/collection/`、`domain/account/permission.ts`、`docs/feature-map.md`、翻譯檔（出處）
  - 驗證：`grantRule.test.ts`、`permission.test.ts`、`inviteCode.test.ts`、`holdingSource.test.ts`
  - 對應：story-01 AC-2、AC-5；story-03 AC-2、AC-4、AC-7、AC-8
- [x] T2：兩張表、repository、`INVITE_GRANT_MAX`
  - 影響：`db/schema.ts`、`drizzle/0021_invites.sql`、`persistence/*InviteRepository.ts`、`config/env.ts` 與所有設定範本
  - 驗證：`inviteRepository.cases.ts`（記憶體版＋PGlite）、`env.test.ts`、`migrations.test.ts`
  - 對應：story-01 AC-1；story-03 AC-1、AC-3、AC-9
- [x] T3：use case：查碼、拿自己的碼、記邀請；發放時查邀請紀錄
  - 影響：`application/invite/`、`application/collection/grantHoldings.ts`、`di/`
  - 驗證：`application/invite/*.test.ts`、`grantHoldings.test.ts`
  - 對應：story-01 AC-1、AC-2；story-02 AC-3、AC-9；story-03 AC-1～AC-6、AC-8
- [x] T4：打開連結、登入頁、登入成功後記邀請
  - 影響：`app/invite/[code]/route.ts`、`app/lib/localeProxy.ts`、`login/page.tsx`、`LoginPage.tsx`、`actions/auth.ts`、`auth/inviteCookie.ts`
  - 驗證：`route.test.ts`、`login/page.test.tsx`、`auth.test.ts`、`localeProxy.test.ts`
  - 對應：story-02 AC-1～AC-9；story-03 AC-6
- [x] T5：考卷清單的邀請區塊
  - 影響：`exam/page.tsx`、`InviteCard.tsx`、`CopyButton.tsx`、`presentation/lib/share.ts`
  - 驗證：`InviteCard.test.tsx`、`share.test.ts`；專案外的暫時頁面用 headless 瀏覽器量 375／390／414 寬
  - 對應：story-01 AC-1～AC-4、AC-6；story-02 AC-10

### 產出前對照

- 未被任務負責的 AC：無
- 對不到 AC 的任務：無

## 待釐清

- [x] 無
