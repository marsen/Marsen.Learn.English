# Design: 第一次交卷 100% 送 1 份考卷

**來源**：marsen/Marsen.Backlog#381（判級 `build`，不寫 spec）。發放框架沿用 [#370 design](../../370-[Marsen.Learn.English]%20要擁有才能考＋發放規則：註冊隨機送、交卷解鎖/designs/design-ownership-grants.md)，不重構。

## 0. 一句話

學生**第一次**交某份**完整考卷**就 40/40 → 打開成績頁時，從可解鎖池隨機送 1 份沒擁有的考卷（`source = 'perfect'`，冪等鍵 `set:<setId>#1`），成績頁顯示「你得到一份新考卷」。

## 1. 觸發事件：交卷（`handIn`）

`domain/collection/grantRule.ts` 的 `GrantEvent` 改成可辨別的 union：

| 事件 | 欄位 | 規則 |
|---|---|---|
| `visit`（原有） | accountId、roles、accountCreatedAt、at | `signupRule`、`weeklyRule`（開頭加事件種類判斷，行為不變） |
| `handIn`（新增） | accountId、roles、setId、at（＝那筆作答的 submittedAt）、perfectFullExam、firstHandIn | `perfectRule` |

`perfectRule`：學生（`isStudent`，老師兼學生也算）＋`perfectFullExam`＋`firstHandIn` 才成立 →
`{ source: "perfect", eventKey: "set:<setId>", count: 1, pick: "random", acquiredAt: at, unlessHolds: [] }`。

`perfectFullExam` 由 domain 純函式 `isPerfectFullExam(paper, result)`（`domain/examSet/fullExam.ts`）算：`isFullExamPaper(paper) && total > 0 && score === total`。單段考卷一律 false。

## 2. 三個觸發點 → 一個地方：打開成績頁

交卷有三條路：手動交卷（`SubmitExam`）、逾時結算（`SettleOverdueAttempts`）、回來看時補結算（`SettleAttemptOnView`）。三條都會落在成績頁，所以**發放不放在交卷流程**，放在成績頁：

```
成績頁 page.tsx
  settleAttemptOnView()      ← 沒交的先結算（原有）
  rewardFirstPerfect()       ← 新增：只看存好的作答，跑 handIn 事件
  getAttemptResult()         ← 取成績（原有）
```

`SubmitExam`、`handIn`、兩個結算 use case **都不改**。逾時結算後學生沒回來看成績頁 → 不送，下次打開那筆成績頁才送（冪等，見 5）。

新 use case：`application/collection/rewardFirstPerfect.ts`（`RewardFirstPerfect`），DI 在 `infrastructure/di/examSetContainer.ts` 的 `rewardFirstPerfect()`。

## 3. 「第一次交卷」怎麼判

不新增欄位。`attempts.listSubmittedByAccount(accountId)` 篩出同一個 setId，交卷時間最早的那一筆（同時交卷再比開始時間、id，結果固定）就是第一次；這次打開的作答 id 等於它才算 `firstHandIn`。

- 路人交卷後認領到帳號的作答算在內（它是那個帳號的作答）；認領動作本身不觸發，之後打開那筆成績頁才跑
- 路人（沒登入）不跑：成績頁的 actor 是 null 直接回 `granted: false`
- 別人的作答：`attempt.accountId !== actor.id` 直接回 `granted: false`，不透露

## 4. 失敗隔離

- 交卷、成績在進成績頁前已經存好（交卷流程完全沒碰發放）
- 發放丟例外（資料庫錯誤）**不接**（憲章 VIII），交給最終防線：成績頁顯示共用錯誤頁；重新整理就再跑一次，冪等所以只送一次（AC-8）

## 5. 冪等鍵與併發

- 沿用 `HoldingRepository.grantRandom`（一句 INSERT…ON CONFLICT DO NOTHING＋`exam_set_holdings_grant_uq`：帳號、來源、source_ref 唯一）
- source_ref＝`set:<setId>#1`：每份考卷每個帳號一輩子只送一次；同時開兩次、交卷後重新整理也只寫 1 筆（AC-10，PGlite 上同時跑兩次驗過）
- 池子空：`grantRandom` 什麼都不寫、鍵沒用掉，不報錯（AC-6）。之後有新考卷上架、再打開那筆成績頁會補送
- 不改 SQL、不改 schema（`source` 是 text；schema.ts 只更新註解）

## 6. 成績頁怎麼知道「這次」有送

不用網址參數。holding port 加：

```ts
findGrant(accountId, source, sourceRef): Promise<{ setId; acquiredAt } | null>
```

顯示條件：`findGrant(actor, "perfect", "set:<setId>#1")` 存在，**而且** `acquiredAt` 等於這筆作答的 `submittedAt`（規則把 acquiredAt 設成交卷時間）。所以：

- 送的那一筆作答：每次打開都顯示（重新整理也一樣）
- 同一份考卷之後的作答：acquiredAt 對不上，不顯示
- use case 只回 `{ granted: boolean }`，不帶是哪一份（AC-12）

畫面：`<Alert>`（info）＋`<RichMsg id="result.perfectGrant" />`，放在標題下、成績上方，連結 `<exams>` 連到學生的考卷清單 `/exam`（`LocaleAnchor` 帶語言，整頁換頁，「新」和紅點跟著更新）。手機只多一行，連結點擊區跟登入連結一樣 44px。

## 7. 其他跟著帶上的

- `HoldingSource`、`GrantSource`、`GRANT_SOURCES` 加 `"perfect"` → 新考卷通知（紅點、「新」標籤）自動列入
- 管理員帳號頁的「各來源幾份」加 `perfect`（翻譯 `examSet.holdingSource.perfect`：滿分送／Perfect score gift），不加的話那個來源不會列在明細裡

- 邊角情況：老師兼學生可能抽到剛考完、本來沒擁有的那份；只多一筆擁有，不影響能考的範圍，不處理（主管決定，依憲章 IV、AC-13；`unlessHolds` 比的是 source 不是 setId，排除要改共用的 grantRandom SQL）

## 8. AC-7 與程式的差異

AC-7 寫「逾時自動交卷、補結算拿到 40/40（且是第一次）→ 照樣送」。**目前逾時一律記成白卷**（`handIn.ts` 的 `normalizeAnswers(overdue ? {} : …)`，0 分），實際不會發生結算交出 40/40。

本設計不分交卷方式（只看存好的作答），所以邏輯上涵蓋；驗證用假資料：直接寫一筆交卷時間＝期限、40/40 的作答，打開成績頁照樣送（`rewardFirstPerfect.test.ts` 的 AC-7 案例）。日後若改成逾時用暫存答案批分，不用改這裡。

## 9. 測試對照

| AC | 測試 |
|---|---|
| 1 | `rewardFirstPerfect.test.ts`（送 1 份、source、新考卷通知）、`fullExamFlow.test.ts`（真的完整考卷交 40/40） |
| 2 | `RichMsg.test.tsx`（文案、連結）；`messages.test.ts`（各語言 key 一樣） |
| 3、4、5、6、7、11、12、13 | `rewardFirstPerfect.test.ts`；`grantRule.test.ts`（規則條件、事件不互相觸發） |
| 8 | `rewardFirstPerfect.test.ts`、`fullExamFlow.test.ts`（grantRandom 丟例外：SubmitExam ok、分數 40/40；之後補送一次） |
| 10 | `holdingRepository.cases.ts`（記憶體版＋PGlite 同時跑兩次只有 1 筆）、`rewardFirstPerfect.test.ts` |
| domain | `fullExam.test.ts`（`isPerfectFullExam`）、`grantRule.test.ts` |
