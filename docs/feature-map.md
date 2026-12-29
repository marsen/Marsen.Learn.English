# Feature map：路由 → 功能 → 角色

<!-- 這份檔案由 src/app/lib/featureMap.test.ts 產生，跟程式不一致時測試會失敗。重產：pnpm feature-map -->

由程式產生：頁面的守門（`src/app/[locale]/**/page.tsx`）對照 `src/domain/account/permission.ts` 的 `ROLE_PERMISSIONS`、`GUEST_PERMISSIONS`。
改了頁面、守門或權限後跑 `pnpm feature-map` 重產。只有「主要操作」一欄手寫，重產時會保留；新頁面會是「（待補）」，補上一行才會過測試。

- 網址前面都有語言（`/zh-TW`、`/en`），表裡省略
- 「需要的功能」有好幾個時，有其中一個就能進
- 表上只有進得去的那道門；進去之後內容再依功能判斷的（考卷開放對象與擁有、看正解、總覽依角色分區…）在各 use case 裡
- 「要登入」的頁面，沒有角色的帳號也進得去（等同路人的功能）

## 路由

| 路由 | 守門 | 需要的功能 | 能用的角色 | 主要操作 |
| --- | --- | --- | --- | --- |
| `/` | 公開 | — | admin、teacher、student、路人 | 首頁：介紹網站，開始試考（管理員指定的公開考卷） |
| `/admin` | 要登入 | — | admin、teacher、student | 總覽：依角色顯示老師的待審、管理員的近況與試考設定、學生的考試摘要（含下一份新考卷何時到） |
| `/admin/accounts` | 要登入＋功能 | `manageRoles` | admin | 管理帳號：新增帳號、勾選角色、依角色篩選、看每個帳號擁有幾份考卷（來源、哪幾份） |
| `/admin/reviews` | 要登入＋功能 | `viewReviewLog` | admin | 審稿紀錄：每位老師審了幾套（算老師費用） |
| `/admin/sets` | 要登入＋功能 | `uploadSets`、`reviewSets` | admin、teacher | 題組清單：篩選、設定開放對象、刪除（管理員）、看已刪除 |
| `/admin/sets/[setId]` | 要登入＋功能 | `reviewSets` | teacher | 審稿：聽錄音、逐題評估、送出審核結果 |
| `/admin/sets/[setId]/edit` | 工作室關卡（只有本機） | `useStudio` | admin | 工作室：審題、逐片聽錄音、重錄、選版、打包 |
| `/admin/sets/upload` | 要登入＋功能 | `uploadSets` | admin | 上傳題組（set.json＋錄音） |
| `/admin/stats` | 要登入＋功能 | `setExamAccess` | admin | 每月統計（唯讀）：路人開考、交卷、不同瀏覽器、平均得分率、滿分，登入碼寄出與使用；每月一張表、各考卷一張表，只列已月結的月份 |
| `/exam` | 公開 | — | admin、teacher、student、路人 | 考卷清單：選一張考卷開始考（學生只列擁有的、寫怎麼來的，看清單時送註冊、每週的考卷；老師列所有上架的，含待審），標出考過的與最高分；學生另有自己的邀請連結（複製、分享） |
| `/exam/[setId]` | 公開 | — | admin、teacher、student、路人 | 考試：聽錄音作答、交卷 |
| `/exam/history` | 要登入＋功能 | `keepRecords` | teacher、student | 考試紀錄：自己考過的每一場 |
| `/exam/result/[attemptId]` | 公開 | — | admin、teacher、student、路人 | 成績：分數、每題對錯（會員另看正解、逐字稿依據，可以聽錄音裡答案那一句） |
| `/login` | 公開 | — | admin、teacher、student、路人 | 登入／註冊：用 Google 繼續（有設金鑰才有），或寄登入碼、輸入登入碼；從邀請連結（`/invite/<碼>`）來的顯示邀請說明，可以先試考 |
| `/privacy` | 公開 | — | admin、teacher、student、路人 | 隱私權政策：收集哪些資料、用途、處理資料的服務、cookie、保存與刪除、聯絡方式 |

## 角色 → 功能

| 功能 | admin | teacher | student | 路人 |
| --- | :---: | :---: | :---: | :---: |
| `uploadSets` | ✓ |  |  |  |
| `reviewSets` |  | ✓ |  |  |
| `setExamAccess` | ✓ |  |  |  |
| `takeExam` |  | ✓ | ✓ | ✓ |
| `takeAllExams` |  | ✓ |  |  |
| `viewResult` |  | ✓ | ✓ | ✓ |
| `viewAnswerKey` |  | ✓ | ✓ |  |
| `keepRecords` |  | ✓ | ✓ |  |
| `inviteFriends` |  |  | ✓ |  |
| `manageRoles` | ✓ |  |  |  |
| `viewReviewLog` | ✓ |  |  |  |
| `useStudio` | ✓ |  |  |  |
