# Design: 第一次交卷 100% 送 1 份考卷

**來源**：marsen/Marsen.Backlog#381（判級 `build`，不寫 spec）。發放框架沿用 [#370 design](../../370-[Marsen.Learn.English]%20要擁有才能考＋發放規則：註冊隨機送、交卷解鎖/designs/design-ownership-grants.md)，不重構。

## 0. 一句話

學生**第一次**交某份**完整考卷**就 40/40 → **交卷那一刻**從可解鎖池隨機送 1 份沒擁有的考卷（`source = 'perfect'`，冪等鍵 `set:<setId>#1`），成績頁顯示「你得到一份新考卷」。

**不補送（Marsen 2026-12-19，PR #94 確認 ③）**：獎勵只在該學生對這份考卷的第一次交卷那一刻判定。當時池子空、或當時帳號不是學生角色 → 不送；之後打開成績頁、新考卷上架、加上學生角色都不補送。

## 1. 觸發事件：交卷（`handIn`）

`domain/collection/grantRule.ts` 的 `GrantEvent` 改成可辨別的 union：

| 事件 | 欄位 | 規則 |
|---|---|---|
| `visit`（原有） | accountId、roles、accountCreatedAt、at | `signupRule`、`weeklyRule`（開頭加事件種類判斷，行為不變） |
| `handIn`（新增） | accountId、roles、setId、at（＝那筆作答的 submittedAt）、perfectFullExam、firstHandIn | `perfectRule` |

`perfectRule`：學生（`isStudent`，老師兼學生也算）＋`perfectFullExam`＋`firstHandIn` 才成立 →
`{ source: "perfect", eventKey: "set:<setId>", count: 1, pick: "random", acquiredAt: at, unlessHolds: [] }`。

`perfectFullExam` 由 domain 純函式 `isPerfectFullExam(paper, result)`（`domain/examSet/fullExam.ts`）算：`isFullExamPaper(paper) && total > 0 && score === total`。單段考卷一律 false。

## 2. 觸發點：交卷那一刻（SubmitExam）

交卷有三條路：手動交卷／錄音播完自動交卷／回來續交（都走 `SubmitExam`）、逾時結算（`SettleOverdueAttempts`）、回來看時補結算（`SettleAttemptOnView`）。後兩條一律記白卷（`handIn.ts` 的 `normalizeAnswers(overdue ? {} : …)`，#293），不可能全對，所以**只接 SubmitExam**（PR #94 確認 ①）。

```
SubmitExam
  handIn()                       ← 存答案、批改（原有）；條件式寫入，一筆作答只會成功一次
  r === "submitted" 才往下         ← 已交過、白卷都不跑
  RewardFirstPerfect.execute()   ← 新增：判定並發放，一筆作答最多一次
成績頁 page.tsx
  settleAttemptOnView()          ← 沒交的先結算（原有）
  PerfectGrantNotice.execute()   ← 新增：只讀，看那次有沒有送
  getAttemptResult()             ← 取成績（原有）
```

- `RewardFirstPerfect`（`application/collection/rewardFirstPerfect.ts`）由 `SubmitExam` 的建構參數 `HandInReward` 注入；DI 在 `examSetContainer.ts` 的 `submitExam()`
- `PerfectGrantNotice`（`application/collection/perfectGrantNotice.ts`）只讀，DI `perfectGrantNotice()`
- 成績頁、路人認領、新考卷上架、加角色都**不會**呼叫 `RewardFirstPerfect`，所以不會補送

## 3. 「第一次交卷」怎麼判

不新增欄位。交卷寫入後，`attempts.listSubmittedByAccount(accountId)` 篩出同一個 setId，交卷時間最早的那一筆（同時交卷再比開始時間、id，結果固定）就是第一次；這次交的作答 id 等於它才算 `firstHandIn`。

- 路人（沒登入）交卷：actor 是 null，不判。之後認領到帳號也不送（交卷那一刻不是學生帳號）；那筆認領的作答仍算這個帳號對這份考卷的第一次，所以之後再考全對也不送
- 角色用**交卷當下**的 actor：只有老師時考出 40/40 不送，之後加學生角色也不補

## 4. 失敗隔離

- `handIn` 先把答案、成績存好，才跑發放
- 已定「發放失敗不能讓交卷失敗」：`SubmitExam` 包住 `RewardFirstPerfect`，例外 `console.error` 後回交卷成功（`rewardOnce`）。這是業務規則要求的隔離，有明確理由（憲章 VIII 的例外：記 log、不靜默），不是怕當掉
- 失敗就是這次沒送：不補送（③），成績頁也不會顯示提示（AC-8）

## 5. 冪等鍵與併發

- 「判定」只在 `handIn` 條件式寫入成功（`r === "submitted"`）的那一個請求跑，同一筆作答重按交卷會拿到 `already_submitted`、不跑
- 發放沿用 `HoldingRepository.grantRandom`（一句 INSERT…ON CONFLICT DO NOTHING＋`exam_set_holdings_grant_uq`：帳號、來源、source_ref 唯一），source_ref＝`set:<setId>#1`：每份考卷每個帳號一輩子只送一次（AC-10，PGlite 上同時跑兩次驗過）
- 判定結果＝資料庫有沒有那一筆。池子空：`grantRandom` 什麼都不寫、不報錯（AC-6）；之後沒有任何路徑會再判，所以不補送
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

AC-7 寫「逾時自動交卷、補結算拿到 40/40（且是第一次）→ 照樣送」。**目前逾時一律記成白卷**，實際不會發生結算交出 40/40；Marsen 2026-12-19 確認接受現況（PR #94 ①，保留答案另開 marsen/Marsen.Backlog#382）。錄音播完自動交卷、回來續交走 `SubmitExam`，照常判定。日後 #382 讓逾時用暫存答案批分時，要在結算路徑也接 `RewardFirstPerfect`。

## 9. 測試對照

| AC | 測試 |
|---|---|
| 1 | `rewardFirstPerfect.test.ts`（送 1 份、source、新考卷通知）、`fullExamFlow.test.ts`（真的完整考卷經 SubmitExam 交 40/40，當下就送；再按交卷不多送） |
| 2 | `RichMsg.test.tsx`（文案、連結）；`messages.test.ts`（各語言 key 一樣）；`PerfectGrantNotice` 在 `rewardFirstPerfect.test.ts` |
| 3、4、5、6、11、12、13 | `rewardFirstPerfect.test.ts`；`grantRule.test.ts`（規則條件、事件不互相觸發） |
| 7 | `fullExamFlow.test.ts`（超過期限交：白卷、不判、不送） |
| 8 | `fullExamFlow.test.ts`（grantRandom 丟例外：SubmitExam ok、分數 40/40、記 log；成績頁不顯示、之後不補送） |
| 10 | `holdingRepository.cases.ts`（記憶體版＋PGlite 同時跑兩次只有 1 筆）、`rewardFirstPerfect.test.ts` |
| 不補送（③） | `rewardFirstPerfect.test.ts`「不補送」：池子空後上架、非學生後加學生角色、第一次交卷沒送（發放失敗）→ 成績頁、重考都不送 |
| domain | `fullExam.test.ts`（`isPerfectFullExam`）、`grantRule.test.ts` |
