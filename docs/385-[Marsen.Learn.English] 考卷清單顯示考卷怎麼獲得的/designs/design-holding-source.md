# Design: 考卷清單顯示考卷怎麼獲得的

**來源**：marsen/Marsen.Backlog#385（判級 `build`，不寫 spec）。擁有表見 #368、#370，滿分送見 #381，之後的邀請是 #354。

## 0. 一句話

學生看得到每份擁有的考卷是怎麼來的（註冊送、每週送、滿分送…）：考卷清單一直標著；標「新」的地方（鈴鐺面板、總覽推薦卡）也標。資料就是擁有表的 `source`，不改發放規則、不改能不能考、沒有 migration。

## 1. 每種出處怎麼顯示

翻譯 `examSet.holdingSource.*`，學生和管理員帳號頁共用。值的順序就是顯示順序（`HOLDING_SOURCES`）。

| source | zh-TW | en | 會標「新」 |
|---|---|---|---|
| `signup` | 註冊送 | Sign-up gift | 會 |
| `weekly` | 每週送 | Weekly gift | 會 |
| `perfect` | 滿分送 | Perfect score gift | 會 |
| `trial` | 試考帶入（原「試考認領」） | From your trial | 不會 |
| `legacy` | 原有考卷（原「舊會員」） | Already yours | 不會 |

「新」的判斷（`newExamsOf`）不變：規則送的、還沒開考過。

| 地方 | 什麼時候標 |
|---|---|
| 考卷清單 `/exam` | 有有效擁有就一直標（開考後「新」消失，出處還在）。公開考卷剛好有擁有時，出處和「公開」都有 |
| 鈴鐺面板 | 列出來的每一份，標題下一行 |
| 學生總覽推薦卡 | 那份有「新」才標；沒有「新」不標 |

不標：沒有擁有紀錄的（例如公開考卷）、路人、沒有學生角色的帳號。純老師也有 #370 回填的 `legacy`，所以要用角色擋，條件跟鈴鐺一樣（`roles` 有 `student`）；老師兼學生照學生標。

樣式：共用元件 `HoldingSourceLabel`，次要文字色、獨立一行，放在標題下面，不放右邊「新」「公開」那一欄（手機上會把標題擠窄）。

## 2. 資料怎麼走

```
exam_set_holdings.source（text，不改）
 ├─ HoldingRepository.activeSources(accountId): Map<setId, HoldingSource>   ← 新增，只讀
 │    └─ ListAvailableExams → AvailableExam.source → ExamList
 └─ HoldingRepository.activeGrants(accountId)：多回 source                  ← 原有
      └─ GetNewExams → NewExamsView.exams[].source → 鈴鐺面板、總覽推薦卡
```

- `activeSetIds`、`canTake`、`permission.ts`、頁面守門都不動：能不能考仍只看 `activeSetIds`，出處只拿來顯示
- 考卷頁（`OpenExam`）共用 `toAvailableExam`，出處固定 `null`（那一頁不顯示）
- 總覽的 use case（`GetStudentDashboard`）不改；推薦卡用頁面本來就會拿的 `GetNewExams`

## 3. 不認得的值

`source` 是 text，退版時資料庫可能有舊程式不認得的值。`activeSources` 用 `isHoldingSource` 檢查，不認得的不放進 Map → 沒有標籤、不報錯；考卷照常列出、照常能考。
`activeGrants` 的 SQL 只撈 `GRANT_SOURCES`，不認得的本來就不算「新」，維持原樣。

## 4. 加一種出處要改哪些檔案（給 #354 用）

`invited`、`invite` 若是兩個值，兩個都照做：

1. `src/domain/collection/holding.ts`：`HOLDING_SOURCES` 加值（位置就是管理員頁的顯示順序）；要標「新」、進紅點的，`GRANT_SOURCES` 也加
2. `messages/zh-TW.json`、`messages/en.json`：`examSet.holdingSource.<值>` 各加一句
3. `src/presentation/components/exam/HoldingSourceLabel.tsx`：`SOURCE_STYLE` 加一筆 emoji 和顏色（#388），漏了型別檢查會失敗
4. `src/presentation/lib/holdingSource.test.ts`：用字和 `GRANT_SOURCES` 整份寫死，加值要一起更新，否則測試會失敗

漏翻譯：`holdingSource.test.ts` 逐一檢查每個值在每種語言都有非空文字，會失敗。
不用改：考卷清單、鈴鐺、總覽、管理員帳號頁、repository；`source` 是 text，不用 migration。
發放規則本身（`grantRule.ts` 的規則和觸發事件）是 #354 的工作，不在這份清單。

## 5. 不做

老師和路人的清單、考試頁、成績頁、考試紀錄；拿到日期、誰送的、依出處篩選；通知信、彈窗、總覽另做提示；整句說明；預先加「朋友加入送」。

## 6. 測試對照

| AC | 測試 |
|---|---|
| 1、2、7、6 | `application/exam/examFlow.test.ts`（出處）；`ExamList.test.tsx`（標籤） |
| 3、4 | `newExams.test.ts`、`ExamList.test.tsx`、`NewExamsBell.test.tsx` |
| 5 | `StudentDashboard.test.tsx` |
| 8、9 | `presentation/lib/holdingSource.test.ts`；不認得的值：`holdingRepository.cases.ts`（記憶體版＋PGlite）、`examFlow.test.ts` |
| 10 | 編譯後的 CSS＋headless 瀏覽器量 375／390／414 寬（專案外的暫時頁面，不提交） |
| 11 | 原有的發放、能不能考、紅點測試照舊通過；`AccountManager.test.tsx`（來源順序不變） |
