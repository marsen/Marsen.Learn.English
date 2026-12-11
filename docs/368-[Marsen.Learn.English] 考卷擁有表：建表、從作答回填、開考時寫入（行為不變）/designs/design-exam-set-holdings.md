# Design: 考卷擁有表（建表、從作答回填、開考時寫入，行為不變）

**來源**：marsen/Marsen.Backlog#368 的驗收條件（判級 `build`，不寫 spec）；願景與拍板見 #354（「以終為始規劃」「Marsen 拍板」兩則留言）

| AC | 內容 |
|---|---|
| AC-1 | 新表 `exam_set_holdings`（帳號、題組、scope、source、source_ref、acquired_at、released_at、max_uses）；同一 (帳號, 題組, scope) 只能有一筆有效；不刪資料列 |
| AC-2 | migration 從 `exam_attempts` 回填（source=legacy） |
| AC-3 | 開考時寫入一筆（已有就略過）；`canTake` 還不看它，網站行為不變 |
| AC-4 | 結構要能長到 #354 決定的發放規則、名鑑、交換、碎片 |

## 內容

### 1. 最終願景的領域模型（新領域 `collection`）

本步只做「擁有」這張表。下面先講最後會長成什麼樣，說明本步的欄位為什麼這樣定、之後為什麼不用重建。

**Holding（擁有）**：某帳號在一段時間內擁有某題組（整份或其中一段）。

- 一筆＝一段擁有期間 `[acquired_at, released_at)`。`released_at` 是 null 就是「有效」（現在擁有）
- 不刪資料列：送出、交換掉、到期都只填 `released_at`。名鑑、統計、交換歷史都靠留下來的資料列
- `scope`：`full`（整份）、`s1`～`s4`（完整考卷的某一段，碎片／局部考用）。單段考卷（2.x）只會是 `full`
- `source`＋`source_ref`：從哪裡來（下面「發放規則」）
- `max_uses`：可用次數，null＝不限（拍板 7：不限，欄位保留）

**GrantRule（發放規則，拍板 3、4）**：寫在程式裡，加活動＝小 PR，不做後台編輯器。

| 部分 | 意思 | 例子 |
|---|---|---|
| 觸發事件 | 什麼時候檢查 | 註冊、交卷、每週、高分 |
| 條件 | 這次要不要給 | 交卷就給；分數達標才給 |
| 給什麼 | 幾份、怎麼挑、從哪個池 | 隨機 3 份（份數讀環境變數）；自選 1 份；池＝可解鎖池（合格、上架、自己還沒有效擁有的） |
| 限制 | 頻率、冪等 | 每個帳號只給一次；每週一次；同一次交卷只給一次 |

每次發放寫入的資料列：`source`＝規則 id（例如 `signup`、`submit_unlock`；確切名稱等上線那一步再定），`source_ref`＝這次發放的冪等鍵。

- 冪等鍵＝「事件鍵＋第幾份」，例如註冊給 3 份：`<帳號 id>#1`～`#3`；交卷解鎖：`<作答 id>#1`；每週認領：`2026-W50#1`
- 頻率限制靠冪等鍵的寫法表達（每週一次＝事件鍵是週次），不另外存「上次領的時間」
- 到第 3 步（第一個規則上線）再加部分唯一索引 `(account_id, source, source_ref) WHERE source_ref IS NOT NULL`。重試、連按兩次時就算隨機挑到別的考卷，也會撞在同一個「第幾份」上被擋下，不會多給
- 隨機挑選、寫入在一句 SQL 裡完成（`INSERT … SELECT … ORDER BY random() LIMIT n ON CONFLICT DO NOTHING`），不用互動式交易
- 不是規則來的：`legacy`（擁有表之前就考得到的）、之後的 `trade`、`gift`、`purchase`，一樣寫在 `source`，`source_ref` 填交換單、訂單編號

**自選**（高分獎勵、每週認領）要有「待選」的東西：使用者還沒挑，就還不知道 `set_id`。不放進本表（本表 `set_id` 必填），到那一步用代幣帳本（第 6 步）或「待選額度」另一張表處理，本表不用改。

**名鑑**（第 4 步）：已收集＝這個帳號擁有過的題組數（`count(distinct set_id)`），總數＝可收集的題組數。收集器上限＝寫入時多一個「有效筆數 < 上限」的條件，同一句 SQL。

**交換、送題**（第 7 步）：一句 SQL 完成「先放掉、再給對方」：

```sql
WITH released AS (
  UPDATE exam_set_holdings SET released_at = now()
  WHERE id = $holding AND account_id = $from AND released_at IS NULL
  RETURNING set_id, scope
)
INSERT INTO exam_set_holdings (account_id, set_id, scope, source, source_ref, acquired_at)
SELECT $to, set_id, scope, 'trade', $tradeId, now() FROM released
ON CONFLICT DO NOTHING;
```

要記「為什麼放掉」時再加可空欄位（例如 `released_reason`、`released_ref`），只加欄位，一次上線。

**碎片、局部考**（第 8 步）：`scope` 是 `s1`～`s4` 的資料列；集齊四段換整份＝一條發放規則（觸發：拿到碎片；條件：四段都有效擁有；給：`full`）。

**使用次數**（第 5 步，若要）：數這筆擁有期間內的作答，或加 `used_count` 用條件式 UPDATE（`WHERE used_count < max_uses`）扣，都不用重建表。

**能不能考**（第 2 步）：集中在 `canTake(roles, set, holding)`；老師用新權限不受擁有限制（拍板 5）；不揭露沒擁有的考卷存在。

> neon-http 沒有互動式交易：上面每一個「檢查＋寫入」都是一句條件式 SQL，或 `db.batch`（Neon HTTP 以單一交易執行）。

### 2. 本步的 schema

`src/infrastructure/db/schema.ts` 新增 `examSetHoldings`：

| 欄位 | 型別 | 說明 |
|---|---|---|
| `id` | uuid，PK，`defaultRandom()` | 交換、送題要指名是哪一筆 |
| `account_id` | uuid，not null，FK `accounts.id` `on delete cascade` | 只有會員能擁有；路人不寫 |
| `set_id` | text，not null，**不設 FK** | 跟 `exam_attempts`、`exam_review_log` 一樣：題組刪掉（軟刪）、覆蓋後資料列還在 |
| `scope` | text，not null | `full`、`s1`～`s4`；本步只寫 `full` |
| `source` | text，not null | 本步有 `legacy`（開考、回填）、`trial`（路人作答登入後認領） |
| `source_ref` | text，可空 | 冪等鍵；`legacy`、`trial` 是 null（靠部分唯一索引冪等） |
| `acquired_at` | timestamptz，not null，**不給預設值** | 程式傳入（application 的 `now()`），回填用作答開始時間 |
| `released_at` | timestamptz，可空 | null＝有效 |
| `max_uses` | integer，可空 | null＝不限；本步一律 null |

索引：

- `exam_set_holdings_active_uq`：**部分唯一索引** `(account_id, set_id, scope) WHERE released_at IS NULL`（AC-1：同一 (帳號, 題組, scope) 只能有一筆有效；放掉之後可以再拿到，歷史留著）。開頭是 `account_id`，「某帳號擁有哪些」也用這個索引
- 冪等索引 `(account_id, source, source_ref)` 第 3 步再加（本步沒有 `source_ref` 有值的資料，先加用不到）

決定：

- `scope`、`source` 用 text、不加 CHECK，跟 `status`、`access`、`role` 一致；值由 domain 的型別管
- 帳號 FK 用 cascade：沒有帳號的擁有沒有意義（`account_id` 不能為空，不能像作答一樣 set null）。目前沒有刪帳號的功能

### 3. migration `0018`（AC-2）

`pnpm db:generate` 產生建表、建索引，在同一個檔案後面手寫回填（照 `0014` 的做法）：

```sql
-- 既有作答回填擁有（#368）：會員考過的題組各一筆整份，取得時間＝第一次開始考的時間
INSERT INTO "exam_set_holdings" ("account_id", "set_id", "scope", "source", "acquired_at")
SELECT "account_id", "set_id", 'full', 'legacy', min("started_at")
FROM "exam_attempts"
WHERE "account_id" IS NOT NULL
GROUP BY "account_id", "set_id"
ON CONFLICT DO NOTHING;
```

- 包含還沒交卷的、已刪除題組的作答（考過就算擁有過，名鑑要用）
- 包含路人考過、之前已經認領到帳號下的作答（認領後 `account_id` 就有值）；這些回填記成 `legacy`，上線之後新的認領才記 `trial`
- 路人作答（`account_id` 是 null）不回填
- 可以重跑（`ON CONFLICT DO NOTHING`），第 2 步會用到（見下面「交接」）

相容舊版程式：只加資料表，舊版不讀不寫，照常運作（`docs/deploy-cloud-run.md`「加欄位、加資料表：一次上線」）。

**空窗**：migration 跑完到新版上線之間、或新版回滾到舊版時，舊版開考不會寫擁有。本步 `canTake` 不看擁有，所以沒影響；第 2 步改成「要擁有才能考」之前要補（見交接）。

### 4. 開考時寫入（AC-3）

建立作答全站只有 `StartExam` 一條路（#364 調查結果），所以只改這裡。

- 位置：`canTake`、路人識別檢查之後，`SettleOverdueAttempts` 之後、`attempts.create` **之前**
  - 放在建立作答之前：寫擁有失敗（資料庫錯誤）就交給最終防線，不會留下一筆作答卻報錯（避免使用者重按又多一筆作答，#361）；多一筆沒作答的擁有無害
- 只有登入的人（`owner.accountId` 有值）寫，不分角色（老師、學生都寫；老師之後不受擁有限制，但開考照記，規則最簡單）；路人不寫
- 寫入值：`scope='full'`、`source='legacy'`、`source_ref=null`、`acquiredAt=now()`、`maxUses=null`
  - `legacy` 的意思是「擁有表開始管之前，會員考得到就算擁有」。第 2 步改成要擁有才能考之後，開考就不再寫入（擁有改由發放規則給）
- 已有有效的一筆就略過：`INSERT … ON CONFLICT DO NOTHING`（不指定 target，跟 `accountRoles` 寫法一樣）。連按兩次同時寫入，部分唯一索引擋住第二筆，不會報錯
- 不讀不改 `canTake`、`OpenExam`；回傳值不變。網站行為不變

### 4.1 路人作答認領到帳號時寫入（Marsen 決定）

`ClaimGuestAttempts`（路人註冊／登入後把作答移到帳號下）移完之後，每套題記一筆擁有：

- `scope='full'`、`source='trial'`（路人試考過的）、`source_ref=null`、`acquiredAt=now()`（認領的時間）
- 同一套題多次作答只記一筆；已經有有效的（例如登入後也考過）就略過，不改來源
- 冪等：重試時作答已經移走、不會再回傳，不會再寫；連按兩次同時寫入由部分唯一索引擋住
- 縫：作答移走之後、寫擁有之前程式出錯，這次的擁有會漏掉（重試不會補，因為作答已經移走）。本步行為不看擁有，沒影響；第 2 步重跑回填會補成 `legacy`
- 「路人註冊前考過的公開考卷另計」（入門份數怎麼算）留給第 2 步，靠 `source='trial'` 分得出來

### 5. 分層

| 層 | 放什麼 |
|---|---|
| domain `src/domain/collection/holding.ts` | `HoldingScope`（本步只用 `full`，型別列出 `s1`～`s4`）、`HoldingSource`（本步 `legacy`、`trial`，之後一條規則加一個）、`NewHolding` 型別 |
| domain `src/domain/collection/holdingRepository.ts` | port：`grant(h: NewHolding): Promise<boolean>`（真的寫進去回 true，已有有效的回 false）。不提供刪除 |
| application `src/application/exam/startExam.ts` | constructor 多注入 `holdings: HoldingRepository`（放在 `attempts` 後面、`now` 前面），照第 4 節寫入 |
| application `src/application/exam/claimGuestAttempts.ts` | constructor 多注入 `holdings`、`now`，照第 4.1 節寫入 |
| infrastructure `persistence/drizzleHoldingRepository.ts` | `insert … onConflictDoNothing().returning({ id })`，有回傳就是 true |
| infrastructure `persistence/inMemoryHoldingRepository.ts` | 只給測試；照部分唯一索引的規則擋重複有效（放掉的不算），多一個讀全部的方法給測試檢查 |
| infrastructure `di/examSetContainer.ts` | 建 `DrizzleHoldingRepository`，傳給 `StartExam`、`ClaimGuestAttempts` |

發放規則、名鑑、`canTake` 看擁有，本步都不做（YAGNI），型別也不先開。

### 6. 交接給第 2 步（要擁有才能考）

- 第 2 步的 migration 要**再跑一次第 3 節的回填**（可重跑），補上空窗期間舊版開考沒寫到的
- 第 2 步上線後 `StartExam` 不再寫 `legacy`
- 拍板 1「既有會員保留現在考得到的全部」：第 2 步回填「每個既有會員 × 每份合格上架考卷」為 `legacy`，跟本步回填的資料不衝突（撞到有效的就略過）

## 任務

- [x] T1：domain `collection`：`holding.ts`（型別）、`holdingRepository.ts`（port）
  - 影響：`src/domain/collection/`
  - 驗證：`pnpm lint`（domain 不 import 外部套件）、`pnpm build`（型別）
  - 對應：AC-1、AC-4
- [x] T2：schema＋migration `0018`（建表、部分唯一索引、手寫回填）
  - 影響：`src/infrastructure/db/schema.ts`、`drizzle/0018_*.sql`、`drizzle/meta/`
  - 驗證：`pnpm db:generate` 產生的 SQL 有 `WHERE "released_at" IS NULL` 的唯一索引；在**隔離的資料庫**（不是正式、不是 Marsen 的 dev）跑 0000～0018，檢查 `exam_set_holdings` 筆數＝`select count(*) from (select distinct account_id, set_id from exam_attempts where account_id is not null)`；回填 SQL 再跑一次筆數不變
  - 實際：團隊沒有自己的 Neon branch，改用記憶體裡的 PostgreSQL（PGlite）跑全部 migration：取得時間取最早一次、路人作答不回填、重跑筆數不變、重複寫入被擋、放掉後可再寫，都符合。**還沒在 Neon 上實跑**
  - 對應：AC-1、AC-2、AC-4
- [x] T3：`DrizzleHoldingRepository`、`InMemoryHoldingRepository`
  - 影響：`src/infrastructure/persistence/`
  - 驗證：記憶體版的單元測試（同一 (帳號, 題組, scope) 第二筆有效回 false；放掉後可以再給；不同 scope 可以並存）；Drizzle 版在 dev branch 用 T4 的流程手動開考一次，資料表多一筆、再開考不增加
  - 對應：AC-1、AC-3
- [x] T4：`StartExam` 開考寫入＋DI＋既有 10 處 `new StartExam(...)` 補參數
  - 影響：`src/application/exam/startExam.ts`、`src/infrastructure/di/examSetContainer.ts`、`examFlow.test.ts`、`fullExamFlow.test.ts`、`copyModel.test.ts`、`examDeadline.test.ts`、`application/dashboard/studentDashboard.test.ts`
  - 驗證：新測試——會員開考寫一筆 `full`／`legacy`；同一題組再開考不多一筆；老師開考也寫；路人開考不寫；`not_available` 不寫。既有測試不改預期全過（行為不變）；`access.test.ts` 不動
  - 對應：AC-3
- [x] T4.1：`ClaimGuestAttempts` 認領時寫 `trial`＋DI＋既有 6 處 `new ClaimGuestAttempts(...)` 補參數
  - 影響：`src/application/exam/claimGuestAttempts.ts`、`examSetContainer.ts`、`examFlow.test.ts`、`examDeadline.test.ts`
  - 驗證：新測試——兩個瀏覽器同一套題只記一筆 `trial`；重試、已經擁有不多記；沒作答可認領不記
  - 對應：AC-3（Marsen 追加：認領也寫擁有）
- [x] T5：驗收
  - 影響：—
  - 驗證：`pnpm lint`、`pnpm type-check`、`pnpm test`、`pnpm build` 都過；`gh pr checks` 綠
  - 對應：—（驗收關卡，各 AC 共同）

### 產出前對照
- 未被任務負責的 AC：無。AC-4 的「長得到」主要是本文件第 1 節的對應說明，落在 T1（型別留 `s1`～`s4`）、T2（欄位、部分唯一索引）
- 對不到 AC 的任務：T5 是驗收關卡，不是範圍外的工作

## 已定（2026-12-11）

- 路人作答登入後認領到帳號下：**這一步就寫擁有**（`source='trial'`，見 4.1）；回填一樣涵蓋已經認領過的作答（記成 `legacy`）
- 老師開考：照寫，不分角色（沿用 #354「老師不受擁有限制」；能不能考的判斷這步不動）
- 開考寫入的 source 用 `legacy`；帳號 FK 用 cascade（技術決定，照建議）
- 名鑑「已收集」算不算已放掉的：第 4 步再定
- 整份和其中一段能不能並存、集齊四段要不要自動換整份：第 8 步再定。本步 schema 兩種都撐得住

## 待釐清
- （無）
