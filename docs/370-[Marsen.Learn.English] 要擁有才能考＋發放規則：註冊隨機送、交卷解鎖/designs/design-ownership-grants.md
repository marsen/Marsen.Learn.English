# Design: 要擁有才能考＋發放規則（註冊隨機送、每週送一份）

**來源**：marsen/Marsen.Backlog#370 內文（判級 `build`，不寫 spec）；產品規則依 #354「Marsen 拍板（2026-12-11）」，並以 **#370 留言「2026-12-15 Marsen 討論」第 1～9 點為準**（取代本文件舊版的待釐清 Q1～Q3 與「交卷解鎖」規則）；前一步見 [#368 design](../../368-[Marsen.Learn.English]%20考卷擁有表：建表、從作答回填、開考時寫入（行為不變）/designs/design-exam-set-holdings.md)「交接」

| AC | 內容（#370 內文＋2026-12-15 定案） |
|---|---|
| AC-1 | `canTake` 改看擁有；老師加權限，能考所有合格考卷 |
| AC-2 | 既有會員保留現在考得到的全部（`legacy`，migration 補發），並重跑 #368 的回填 |
| AC-3 | 泛用發放規則寫在程式裡：觸發事件＋條件＋給什麼（份數、隨機／自選）＋限制（頻率、冪等），`source` 記規則 |
| AC-4 | 首批規則：註冊隨機送 N 份（環境變數，先 3）、**會員每週送 1 份（不累積）**；**交卷不送**（定案 1、2、7） |
| AC-5 | 上架的考卷進可解鎖池，**不等老師審完**（定案 4）；路人認領的公開考卷另計（`trial`） |
| AC-6 | 考卷清單、開考、考卷頁、學生總覽改走擁有；沒擁有的不揭露存在，不顯示剩幾份（定案 9） |
| AC-7 | 學生總覽提示下一份新考卷何時到；擁有全部時顯示「已擁有全部考卷，新考卷上架後下週再送」，這週不送（定案 8） |
| AC-8 | **新考卷通知**（驗收中追加，#370 留言 2026-12-15）：頂列放通知入口，有新考卷時顯示紅點（帶數字），**點開**才列「你有 N 份新考卷：<名稱>」，點項目直接去考；點開看過紅點就消失；不自動跳出。考卷卡片標「新」到第一次開考（見 5.5） |

不在範圍（定案）：交卷送考卷、碎片、圖鑑（#354 之後做）、通知信、「試用中」標示、老師修正後重算成績、顯示剩幾份。

## 內容

### 0. 一句話

能不能考＝角色＋考卷狀態＋**有沒有擁有**；擁有只從「發放規則」來（加上一次性的 `legacy` 補發、路人認領的 `trial`）。規則是 domain 裡的純資料＋純函式，寫入是 infrastructure 的一句條件式 SQL。觸發只有一種：**會員看自己的考卷**（考卷清單、學生總覽），每次都跑一遍規則，冪等鍵保證不多給。

### 1. 名詞

| 名詞 | 定義 | 出處 |
|---|---|---|
| 擁有 | `exam_set_holdings` 一筆 `released_at IS NULL`、`scope='full'` 的資料列 | #368 |
| 可解鎖池 | **上架（`members`）、沒刪除、沒被老師退回（`status <> 'rejected'`）** 的考卷，扣掉這個帳號已經有效擁有的。待審（`pending_review`）的也在池裡 | 定案 4；domain `isUnlockable` |
| 公開考卷 | `access='public'` 那一張（全站唯一），誰都能考，**不看擁有**，也不在可解鎖池裡 | 現行 `canTake` |
| 一週 | **台灣時間星期一 00:00 起的 7 天**（見 3.2） | 本 design |
| 發放規則 | 觸發事件＋條件＋給什麼＋限制；每次發放的 `source`＝規則 id | 拍板 3、4 |

「上傳後就進池」的落點：這個網站上傳完一律是下架（`unlisted`，`UploadExamSet`），管理員按「上架」才對會員開放。所以進池的時間點是**上架**，不再要求先審過。管理員的上架按鈕本來就不檢查審稿狀態，不用改；只改說明文字（`examSet.accessHint.members`）。

### 2. 能不能考（AC-1、AC-5、AC-6）

#### 2.1 `canTake`（`src/domain/examSet/access.ts`）

```ts
export function canTake(
  roles: readonly Role[],
  set: Pick<ExamSet, "status" | "access"> & Partial<Pick<ExamSet, "deletedAt">>,
  holds: boolean, // 這個帳號有效擁有這張（整份）；路人一律 false
): boolean {
  if (!can(roles, "takeExam")) return false;
  if (set.deletedAt) return false;
  if (set.access === "unlisted") return false;
  if (set.access === "public") return true;                          // 公開考卷不看擁有
  if (can(roles, "takeAllExams") && set.status === "approved") return true; // 老師：合格的全部
  return roles.length > 0 && holds && isUnlockable(set);             // 學生：擁有、而且沒被退回
}
```

- 第三個參數**必填**（不給預設值），編譯器會找出每一個呼叫點，不會漏改
- 用 `boolean` 而不是整筆 holding：這步只要「有沒有」，`max_uses` 一律 null，YAGNI
- `isUnlockable(set)`（`src/domain/collection/pool.ts`）：`access==='members' && !deletedAt && status!=='rejected'`。學生能考＝擁有且 `isUnlockable`，池子和能考用同一個函式，不會兩邊不一致
- 老師只考合格的（AC-1「所有合格考卷」）；老師兼學生、擁有一張待審的，走學生那條也考得到

#### 2.2 被老師退回、被刪除的考卷（團隊決定）

| 情況 | 可解鎖池 | 已擁有的學生 | 理由 |
|---|---|---|---|
| 待審（`pending_review`） | 在 | 能考 | 定案 4、6：不等審、不標示 |
| 老師退回（`rejected`） | **拿掉** | **不能開新的一場**；擁有不收回（不寫 `released_at`）；進行中的照樣交完（#345） | 老師確認有錯，不該再讓人考錯的卷。擁有留著：管理員修好、下架後同編號覆蓋（`UploadExamSet` 會把狀態改回待審）、再上架，擁有的人自動又能考，不用補發。學生可能剛好拿到一張被退回的，少一份不補償：發生機率低、下週照樣送，補償要多記一種來源（YAGNI） |
| 老師改判回合格 | 回到池裡 | 又能考 | 同上，擁有一直在 |
| 刪除 | 拿掉 | 不能開新的一場（同現在） | 同現在；擁有不收回，不影響任何畫面 |
| 下架 | 拿掉 | 不能開新的一場（同現在） | 同現在 |

老師審出錯、覆蓋上傳後，已考過的成績**不重算**（定案 5）：作答的成績在交卷時就存好了，覆蓋不動作答，現行就是這樣，不用改。

#### 2.3 新權限 `takeAllExams`（`src/domain/account/permission.ts`）

- `PERMISSIONS` 加 `"takeAllExams" // 考所有合格考卷，不用擁有（#370）`
- `ROLE_PERMISSIONS.teacher` 加上；學生、管理員不加；`GUEST_PERMISSIONS` 不加
- `permission.test.ts` 加：老師有、學生沒有、路人沒有；老師＋學生（多角色）有
- `docs/feature-map.md` 用 `pnpm feature-map` 重產

#### 2.4 走擁有的地方（集中入口仍是 `canTake`）

`HoldingRepository` 加 `activeSetIds(accountId): Promise<Set<string>>`（一次查完一個帳號的有效擁有；單張判斷也用它，題組數少，少一個方法）。

| 呼叫點 | 改法 | 沒擁有時 |
|---|---|---|
| `ListAvailableExams`（考卷清單） | 先跑發放規則（第 3 節），再查 `activeSetIds`，`canTake(roles, s, owned.has(s.setId))` | 不出現在清單（跟不存在一樣） |
| `OpenExam`（考卷頁） | 登入分支同上（不跑發放）；路人分支不變 | 會員：`notFound`（共用錯誤頁，跟不存在、下架同一個回應）；路人：`login`（同現在） |
| `StartExam`（開考） | 同上；**拿掉 #368 的「開考寫 legacy」**（交接第 2 點） | `not_available`（同不存在） |
| `GetStudentDashboard`（學生總覽） | 先跑發放規則，`available` 改成 `canTake(..., owned.has(...))`；推薦、還沒考過的張數只算擁有的；多回傳 `nextGrant`（第 5.2 節） | 不出現、不計數 |
| 成績頁「再考一次」 | 走 `OpenExam`，自動跟著變 | 沒有按鈕 |

- 續交（#345 `resumable`）不變：自己還有一場在考的作答就讓它交完，不看擁有
- 不揭露：沒擁有的考卷在清單、總覽、考卷頁、開考的回應都跟「不存在」一模一樣；畫面上**不顯示**還有幾份沒擁有（定案 9）
- 不受影響（已檢查）：`ListMyAttempts`、`GetAttemptResult`、`GetAttemptAudio`（看自己的作答）；`GetExamSetAudio`、審稿（看 `reviewSets`）；`sitemap.ts`、`GetTrialExam`、`landingDemo`（只有公開考卷）；`SubmitExam`（交卷不送，定案 1）

### 3. 泛用發放規則（AC-3、AC-4、AC-5）

#### 3.1 形狀（`src/domain/collection/grantRule.ts`，純資料＋純函式）

```ts
/** 觸發事件：會員看自己的考卷（考卷清單、學生總覽） */
export type GrantEvent = {
  type: "visit";
  accountId: string;
  roles: readonly Role[];
  accountCreatedAt: Date;
  at: Date;
};

/** 規則用到的可調參數（application 從 env 注入；domain 不讀 env） */
export type GrantConfig = { signupCount: number };

/** 一次發放要做什麼：infrastructure 照著寫成一句 SQL */
export type GrantPlan = {
  accountId: string;
  source: GrantSource;     // 規則 id，寫進 holdings.source
  eventKey: string;        // 冪等鍵前段；source_ref＝`${eventKey}#${k}`，k＝1..count
  count: number;           // 補到這個份數（同 eventKey 已給過的不重給）
  pick: "random";          // 之後加 { kind: "chosen", setId }
  acquiredAt: Date;
  /** 帳號有這些來源的擁有（含已放掉）就整批不給。寫在同一句 SQL 裡 */
  unlessHolds: HoldingSource[];
};

export type GrantRule = {
  id: GrantSource;
  on: GrantEvent["type"];
  /** 條件＋給什麼＋冪等鍵；條件不成立回 null */
  plan(event: GrantEvent, config: GrantConfig): GrantPlan | null;
};

export const GRANT_RULES: readonly GrantRule[] = [signup, weekly];
```

- `HoldingSource` 加 `"signup" | "weekly"`；`GrantSource = Extract<HoldingSource, "signup" | "weekly">`（`legacy`、`trial` 不是規則）
- 四個部分對到程式：觸發事件＝`on`＋`GrantEvent`；條件＝`plan` 回不回 null＋`unlessHolds`；給什麼＝`count`、`pick`、可解鎖池；限制＝`eventKey`（頻率）＋部分唯一索引（冪等）
- 頻率用冪等鍵表達：一輩子一次＝固定鍵；每週一次＝鍵是那週的星期一。不另存「上次領的時間」

#### 3.2 首批兩條規則

| | `signup`（註冊送） | `weekly`（每週送） |
|---|---|---|
| 觸發 | `visit` | `visit` |
| 條件 | 有 `student` 角色；`unlessHolds: ["legacy"]`（既有會員已經保留全部，不再送） | 有 `student` 角色；**帳號在這週開始之前就建立**（註冊那週已經拿了 N 份，下週才開始每週送） |
| 給什麼 | 可解鎖池隨機 `config.signupCount` 份 | 可解鎖池隨機 1 份 |
| 冪等鍵 | `eventKey="signup"` → `signup#1`～`#N` | `eventKey="week:2026-12-14"`（這週星期一的台灣日期）→ `week:2026-12-14#1` |
| `acquiredAt` | 事件時間 | 事件時間 |

**一週怎麼算（團隊決定）**：台灣時間星期一 00:00 起的 7 天，全站一致。

- 理由：使用者主要在台灣；全站同一個切點，「這週拿過沒」只看一個鍵，不會因為使用者換時區、清 cookie 而多拿或少拿。台灣沒有日光節約，domain 用純算術（UTC+8）就算得出來，不用 `Intl`
- `weekStartOf(at)`（`src/domain/collection/week.ts`）：回傳這週星期一 00:00（台灣）的時間點；`weekKeyOf(at)`：`"YYYY-MM-DD"`（那個星期一的台灣日期）；`nextWeekStartOf(at)`＝`weekStartOf(at)`＋7 天
- 畫面上的「下一份何時到」用 `LocalTime` 照使用者瀏覽器時區顯示那個時間點（#358），不寫死台灣

**不累積**（定案 7）：鍵只有「這週」，沒上線的週不補。**擁有全部時這週不送**（定案 8）：池子空了什麼都不寫，鍵沒用掉；同一週裡有新考卷上架、他又來看，就會拿到（比「下週」早到，不會比較晚）。不另外記「這週跳過」——多存一種狀態才能做到「上架了也要等到下週」，沒有好處。

**為什麼註冊送也掛在 `visit`，不是建立帳號那一刻**：

- 一次解決三種漏發：建帳號後寫擁有失敗（下次看就補）、管理員手動加的學生帳號（`AddAccount` 不經過登入碼）、migration 跑完到新版上線的空窗期註冊的帳號（見 4.3）
- 冪等鍵 `signup#k` 已給過的 k 不會重給，每次跑只是一句很快的 SQL
- **補到 N 份**：註冊時池子不夠，之後池子有新考卷時補到 N 份（用還沒用過的 k）。冪等鍵寫法自然得到，不是另外做的功能
- `unlessHolds: ["legacy"]`：上線前就有的會員（migration 補發 legacy）不會又拿到註冊送的

**為什麼觸發點是「看自己的考卷」（考卷清單、學生總覽），不是每個請求**：

- 「打開網站就送」的意思是使用者一進來就看得到新考卷。登入後預設進總覽、考卷清單是主要入口，這兩個 use case 在讀擁有**之前**先跑規則，同一個請求裡就看得到剛送的，沒有先後順序的問題（版面和頁面在 Next.js 是平行畫的，放版面會跟頁面搶）
- 錄音、成績、server action 等請求不跑，不會每一個 Range 請求都多兩句 SQL
- 在 application 層，測試用記憶體 repository 就能驗

#### 3.3 執行：application `GrantHoldings`（`src/application/collection/grantHoldings.ts`）

```ts
export class GrantHoldings {
  constructor(private readonly holdings: HoldingRepository, private readonly config: GrantConfig) {}
  /** 依序跑所有 on＝event.type 的規則；回傳這次實際給出的 { source, setIds } */
  async handle(event: GrantEvent): Promise<{ source: GrantSource; setIds: string[] }[]>
}
```

- 依序跑（註冊送先，每週送後），`plan` 不是 null 就 `holdings.grantRandom(plan)`
- 不 catch：寫入失敗（資料庫錯誤）交給最終防線（憲章 VIII）
- `ListAvailableExams`、`GetStudentDashboard` 的 constructor 多注入 `grants: GrantHoldings`；只有登入、有 `student` 角色的才會有規則成立（規則自己判斷，use case 不重複判斷）

#### 3.4 寫入：一句條件式 SQL（neon-http 沒有互動式交易）

`HoldingRepository.grantRandom(plan: GrantPlan): Promise<string[]>`（回傳實際寫進去的 `set_id`）。Drizzle 用 `db.execute(sql\`…\`)`：

```sql
WITH free_keys AS (                       -- 還沒用過的冪等鍵（補到 N 份）
  SELECT k, row_number() OVER (ORDER BY k) AS i
  FROM generate_series(1, $count) AS k
  WHERE NOT EXISTS (
    SELECT 1 FROM exam_set_holdings h
    WHERE h.account_id = $account AND h.source = $source
      AND h.source_ref = $eventKey || '#' || k)
),
picks AS (                                -- 從可解鎖池隨機挑
  SELECT set_id, row_number() OVER () AS i FROM (
    SELECT s.set_id FROM exam_sets s
    WHERE s.access = 'members' AND s.deleted_at IS NULL AND s.status <> 'rejected'
      AND NOT EXISTS (
        SELECT 1 FROM exam_set_holdings h
        WHERE h.account_id = $account AND h.set_id = s.set_id
          AND h.scope = 'full' AND h.released_at IS NULL)
    ORDER BY random()
    LIMIT (SELECT count(*) FROM free_keys)
  ) r
)
INSERT INTO exam_set_holdings (account_id, set_id, scope, source, source_ref, acquired_at)
SELECT $account, p.set_id, 'full', $source, $eventKey || '#' || f.k, $acquiredAt
FROM picks p JOIN free_keys f ON f.i = p.i
WHERE NOT EXISTS (                         -- unlessHolds（空陣列時整段不產生）
  SELECT 1 FROM exam_set_holdings h
  WHERE h.account_id = $account AND h.source IN ($unlessHolds…))
ON CONFLICT DO NOTHING
RETURNING set_id;
```

- 冪等＋同時：兩個分頁同時打開，兩句都算出同一組「還沒用過的 k」，第二句撞新的冪等索引 `(account_id, source, source_ref) WHERE source_ref IS NOT NULL`（本步 migration 加），不會多給。挑到同一份考卷時撞 #368 的有效唯一索引，也不會重複擁有
- `ON CONFLICT DO NOTHING` 不指定 target：兩個部分唯一索引任一個撞到都略過（跟 #368 寫法一致）
- 少給的邊角：挑選後、寫入前別的規則剛好給了同一份 → 那一個 k 被略過，這次少一份；k 沒用掉，下次看會補。可接受
- 可解鎖池的條件在 SQL 裡一份、domain `isUnlockable` 一份：記憶體版 repository 用 domain 函式；Drizzle 版用 PGlite 跑同一組案例對照（T3）

`HoldingRepository.hasUnlockable(accountId): Promise<boolean>`：同一個池子條件，`EXISTS` 一句。學生總覽用來決定顯示「下一份何時到」還是「已擁有全部」。

**加一條新規則時要改的地方**（例如之後的分數分級給碎片、送題給朋友）：

| 要改 | 一般規則（隨機） | 自選規則 |
|---|---|---|
| domain `holding.ts` | `HoldingSource` 加規則 id | 同左 |
| domain `grantRule.ts` | 寫一個 `GrantRule`、加進 `GRANT_RULES`；新觸發時 `GrantEvent` 加一型（例如 `submitted`） | `GrantPlan.pick` 加 `{ kind: "chosen"; setId }` |
| 觸發的 use case | 新事件才要：在那裡呼叫 `grants.handle(event)` | 新 use case（使用者選考卷）→ `handle(...)` |
| repository | 不用改 | 加 `grantChosen(plan)`：`INSERT … SELECT … WHERE` 這份在可解鎖池 `ON CONFLICT DO NOTHING` |
| 碎片（scope `s1`～`s4`） | 擁有表不用改（#368 已留 scope）；`grantRandom` 多一個 scope 參數 | 同左 |
| 翻譯檔 | 規則相關的提示文字 | 同左＋選考卷畫面 |
| env | 份數、門檻要可調才加 | 同左 |
| migration | 不用 | 不用（除了待選額度表） |

### 4. migration `0019`（AC-2）

#### 4.1 內容

`pnpm db:generate` 產生新的部分唯一索引，在同一個檔案後面手寫兩段補發：

```sql
-- 發放規則的冪等鍵（#370）
CREATE UNIQUE INDEX "exam_set_holdings_grant_uq" ON "exam_set_holdings"
  ("account_id", "source", "source_ref") WHERE "source_ref" IS NOT NULL;

-- 重跑 #368 回填：補上 #368 上線後空窗、舊版開考沒寫到的（取得時間＝第一次開始考）
INSERT INTO "exam_set_holdings" ("account_id", "set_id", "scope", "source", "acquired_at")
SELECT "account_id", "set_id", 'full', 'legacy', min("started_at")
FROM "exam_attempts" WHERE "account_id" IS NOT NULL
GROUP BY "account_id", "set_id"
ON CONFLICT DO NOTHING;

-- 既有會員保留現在考得到的全部（#370、拍板 1）
INSERT INTO "exam_set_holdings" ("account_id", "set_id", "scope", "source", "acquired_at")
SELECT r."account_id", s."set_id", 'full', 'legacy', now()
FROM (SELECT DISTINCT "account_id" FROM "account_roles" WHERE "role" IN ('student', 'teacher')) r
CROSS JOIN "exam_sets" s
WHERE s."deleted_at" IS NULL
  AND ((s."access" = 'members' AND s."status" = 'approved') OR s."access" = 'public')
ON CONFLICT DO NOTHING;
```

- 「現在考得到的」＝舊版 `canTake` 為 true：有 `takeExam` 的角色（學生、老師）× 合格的上架考卷＋公開考卷。**上架但待審的不補**：舊版考不到，它們照新規則在可解鎖池裡，會員每週拿得到
- 老師之後不用擁有也能考合格的，補給他是為了日後拿掉老師角色也不會掉
- 公開考卷也補：管理員之後換一張公開考卷，舊的那張變回上架，既有會員照樣考得到
- 順序：先重跑 #368（有作答的取最早開始時間），再補其他的（撞到就略過）
- 兩段都可以重跑（`ON CONFLICT DO NOTHING`）

#### 4.2 相容舊版程式

- 只加索引、加資料列；舊版（#368）照常：開考寫的 `legacy` 是 `source_ref` null，不受新索引影響；舊版 `canTake` 不看擁有
- 照 `docs/deploy-cloud-run.md`「加欄位、加資料表：一次上線」，本步一次上線

#### 4.3 空窗（migration 跑完 → 新版上線，幾分鐘）

| 情況 | 結果 |
|---|---|
| 空窗期註冊的帳號 | 沒拿到 legacy。新版上線後他一看考卷清單或總覽就拿到註冊送的 N 份。如果他空窗期開考過（舊版寫了 `legacy`），`unlessHolds` 會擋掉註冊送：留著開考過的那幾份，下週起每週送 |
| 空窗期才上架的考卷 | 既有會員沒補到，進可解鎖池，每週送拿得到；空窗期開考過的人有舊版寫的 `legacy` |

網站流量低、空窗幾分鐘，可接受；不為它多做一次上線。

#### 4.4 回退

| 回退方式 | 影響 |
|---|---|
| Cloud Run 退回 #368 版（migration 不退） | 回到「有角色就能考全部合格的」，擁有表、發放紀錄都留著；舊版開考繼續寫 `legacy`。回退期間開考過的人之後拿不到註冊送（`unlessHolds`），但每週送照常 |
| 退 migration | **不建議**：資料列留著對舊版無害，不需要退 |
| 只停某條規則 | 沒有開關（不做）；把它從 `GRANT_RULES` 拿掉、小 PR |

### 5. 畫面（AC-6、AC-7；文字一律放翻譯檔，`zh-TW`、`en` 都加）

#### 5.1 考卷清單 `/exam`（學生頁面，要手機版）

- 學生：只列擁有的（且能考的）＋公開考卷（順序不變）；不加提示、不顯示剩幾份
- 老師：列全部合格考卷＋公開考卷＋自己擁有的待審考卷（兼學生時）
- 路人：不變（只有公開考卷＋`GuestHint`）
- 版面不變，手機版沿用現有

#### 5.2 學生總覽（`/admin` 的 `StudentDashboard`，學生頁面，要手機版）

- 「推薦下一張」「還沒考過的 N 張」只算擁有的；都考過了：`recommendRetry` 不變
- `GetStudentDashboard` 多回傳 `nextGrant: { kind: "next"; at: Date } | { kind: "allOwned" } | null`
  - 沒有 `student` 角色：`null`（不顯示）
  - 池子還有：`{ kind: "next", at: nextWeekStartOf(now) }` →「下一份新考卷：<LocalTime day>」`studentDashboard.nextGrant`
  - 池子空了：`{ kind: "allOwned" }` →「已擁有全部考卷，新考卷上架後下週再送」`studentDashboard.allOwned`（定案 8 的文字）
  - 「池子還有」只會出現在「這週已經拿了」或「這週才註冊」的時候（看總覽前剛跑過規則），所以下一份一定是下週一
- 位置：推薦卡內最下面一行小字（手機、電腦同一個位置，不加新卡）；`noExams`（一張都沒有）時也顯示，讓新會員知道什麼時候會有
- 不加新的統計卡、不顯示已收集幾份（圖鑑不在這次，定案 9）

#### 5.3 考卷頁、開考、成績頁

畫面不變；沒擁有＝共用錯誤頁（會員）／登入頁（路人），跟現在不存在的考卷一樣。成績頁不加「解鎖」卡（交卷不送）。

#### 5.4 管理員的上架說明

`examSet.accessHint.members` 改成說清楚上架就進可解鎖池、不用等審稿；老師退回的學生不能考。

#### 5.5 新考卷通知、「新」標籤（AC-8，驗收中追加）

Marsen 先要「打開頁面自動跳氣泡」，同一天改成**像 LINE／FB 的未讀紅點**：不自動跳出，學生點開才看。

**兩個狀態，各自怎麼記（團隊決定）**：

| 狀態 | 意思 | 怎麼判斷 | 存哪裡 |
|---|---|---|---|
| 「新」 | 發放規則送的（`signup`、`weekly`）、有效擁有、**還沒開考過**、現在考得到 | 擁有表 × 作答紀錄（交卷、還沒交都算開考過）× `canTake`；**不另存** | 不存，第一次開考自然消失 |
| 沒看過（紅點） | 「新」而且通知面板還沒點開過 | `exam_set_holdings.notified_at IS NULL` | 新欄位 `notified_at`（migration `0020`） |

- 「新」不存狀態：開考本來就會寫作答，用它判斷就不用在開考時多寫一筆，也不會跟作答不一致
- 「看過」存在擁有那一列：一份考卷一個時間點，不用新表；`legacy`、`trial` 不算新（舊會員補發、自己考過的）
- 點開面板就記看過（不是關掉時）：「看一次就消失」＝點開那一刻就看到了；之後換頁、重新整理紅點都不回來
- 面板點開後列的是**全部「新」的**（不只這次沒看過的）：紅點是「有沒看過的」，面板是「還有哪些新考卷沒考」，第一次開考就從面板和卡片同時消失；沒有就寫「目前沒有新考卷」
- N＞1 時面板逐份列出名稱，每一份都直接連到那份的考卷頁（`/exam/<編號>`，有開始考試按鈕），不另外導去考卷清單
- 老師退回、刪除的考卷不列（考不到）

**畫面**：

- 鈴鐺放在登入後的頂列：手機是上方列（品牌右邊、語言切換前），電腦是內容區上方列（語言切換前）；**只有學生**（AppShell 看 `student` 角色，跟發放規則同一個條件）才有，其他角色不放
- 紅點：`destructive` 色圓點＋數字；手機鈴鐺 44×44，面板靠右、寬度不超過螢幕，項目至少 44px 高
- 「新」標籤：考卷清單每張卡右邊、學生總覽推薦卡標題旁（`primary` 色小標）
- 考試中（手機專注模式）上方列本來就藏起來；電腦上方列的連結用 `LocaleAnchor`（整頁換頁），離開提醒擋得到

**資料怎麼到鈴鐺**：鈴鐺在版面（AppShell）裡，版面跟頁面平行畫，而且瀏覽器端換頁時版面不重畫。所以鈴鐺不在伺服器端拿資料，改成瀏覽器端每次換頁呼叫 server action `loadNewExamsAction` 拿一次（手機、電腦兩個鈴鐺共用 `NewExamsProvider` 的同一份）。頁面（考卷清單、總覽）先跑完發放規則、畫完之後才換頁，所以拿得到剛送的。點開面板呼叫 `markNewExamsSeenAction(setIds)`，只改自己帳號的擁有。

**分層**：

| 層 | 放什麼 |
|---|---|
| domain `collection/newExams.ts` | `newExamsOf(granted, startedSetIds)` → `{ fresh, announce }` |
| domain `collection/holding.ts` | `GRANT_SOURCES` |
| domain `collection/holdingRepository.ts` | port 加 `activeGrants`、`markNotified` |
| application `collection/newExams.ts` | `GetNewExams`（只讀，不跑發放規則）、`MarkNewExamsSeen` |
| infrastructure | 兩版 repository 的新方法、`notified_at` 欄位、DI |
| app | `actions/newExams.ts`、`AppShell` 包 `NewExamsProvider`、考卷清單／總覽頁傳 `newSetIds` |
| presentation | `shell/NewExamsBell.tsx`（provider＋鈴鐺＋面板）、`exam/NewBadge.tsx`、`ExamList`、`StudentDashboard` |

**migration `0020`**：`ALTER TABLE exam_set_holdings ADD COLUMN notified_at timestamptz`（可空）。只加欄位，舊版程式不讀它，照 `docs/deploy-cloud-run.md`「加欄位：一次上線」。已經送出的（dev 驗收時拿到的）是 null，第一次看會有紅點，正好驗收。

### 6. 新環境變數 `SIGNUP_GRANT_COUNT`（AC-4）

- 意思：新會員註冊送幾份考卷。必填、正整數（沿用 `positiveInt`）
- `src/infrastructure/config/env.ts`：schema 加 `SIGNUP_GRANT_COUNT: positiveInt`，`env.signupGrantCount`
- `vitest.setup.ts`、`.github/workflows/ci.yml`、`Dockerfile` build 階段、`.env.example`：佔位值 `3`
- `docs/deploy-cloud-run.md`「上線必作事項」加一行（必填，沒設新版啟動失敗）
- 調大的效果：冪等鍵 `#1..#N` 自然延伸，沒有 `legacy` 的學生下次看考卷時補到新份數；調小不收回
- 每週送的份數固定 1，不做環境變數（定案就是 1，YAGNI）

### 7. 分層

| 層 | 放什麼 |
|---|---|
| domain `account/permission.ts` | `takeAllExams`，老師有 |
| domain `examSet/access.ts` | `canTake(roles, set, holds)` |
| domain `collection/holding.ts` | `HoldingSource` 加 `signup`、`weekly` |
| domain `collection/pool.ts` | `isUnlockable(set)` |
| domain `collection/week.ts` | `weekStartOf`、`nextWeekStartOf`、`weekKeyOf`（台灣時間星期一） |
| domain `collection/grantRule.ts` | `GrantEvent`、`GrantConfig`、`GrantPlan`、`GrantRule`、`GRANT_RULES`（兩條） |
| domain `collection/holdingRepository.ts` | port 加 `activeSetIds`、`grantRandom`、`hasUnlockable` |
| application `collection/grantHoldings.ts` | `GrantHoldings` |
| application `exam/*`、`dashboard/studentDashboard.ts` | 見第 2、5 節 |
| infrastructure `persistence/drizzleHoldingRepository.ts`、`inMemoryHoldingRepository.ts` | 新方法（記憶體版 constructor 收題組清單的來源，用 `isUnlockable` 算池子） |
| infrastructure `di/examSetContainer.ts` | 建 `GrantHoldings`（`env.signupGrantCount`），傳給清單、總覽 |
| infrastructure `config/env.ts` | `SIGNUP_GRANT_COUNT` |
| presentation `StudentDashboard` | 下一份何時到／已擁有全部 |

## 任務

同一個 PR、一次上線（拍板：第 2、3 步一起上線，否則新考卷到不了會員）。

- [ ] T1：權限、`canTake`、可解鎖池、週
  - 影響：`src/domain/account/permission.ts`(+test)、`src/domain/examSet/access.ts`(+test)、`src/domain/collection/pool.ts`(+test)、`week.ts`(+test)
  - 驗證：`pnpm test`——老師考沒擁有的合格上架考卷 true、待審 false；學生擁有的合格、待審 true，退回、下架、刪除 false，沒擁有 false；公開考卷不論擁有都 true；路人只有公開；週：星期一 00:00（台灣）前後、跨年、星期日深夜
  - 對應：AC-1、AC-5
- [ ] T2：domain 發放規則
  - 影響：`src/domain/collection/holding.ts`、`grantRule.ts`(+test)、`holdingRepository.ts`
  - 驗證：`signup`：學生給 `count=N`、鍵 `signup`、`unlessHolds=['legacy']`；只有老師 null。`weekly`：學生、帳號在這週前建立 → `count=1`、鍵 `week:<星期一>`；這週才建立 null；老師 null
  - 對應：AC-3、AC-4
- [ ] T3：repository（含冪等索引的 schema）
  - 影響：`src/infrastructure/db/schema.ts`、`persistence/drizzleHoldingRepository.ts`、`inMemoryHoldingRepository.ts`；devDependency `@electric-sql/pglite`、兩版共用的案例、`drizzleHoldingRepository.pglite.test.ts`、`inMemoryHoldingRepository.test.ts`
  - 驗證：同一組案例跑記憶體版和 PGlite 上的 Drizzle 版（跑全部 migration 建表）：池子 ≥N 給 N 份且都在池內；池子 <N 給全部、之後加考卷再跑補到 N；同一 plan 跑兩次第二次回空；`Promise.all` 同時跑兩次總數仍是 N；`unlessHolds` 有 legacy 時回空；公開、下架、退回、刪除、已擁有的不會被挑，待審的會；`hasUnlockable`、`activeSetIds`。斷言只看份數與集合，不看挑到哪幾份（不會偶爾失敗）
  - 對應：AC-3、AC-4、AC-5
- [ ] T4：migration `0019`
  - 影響：`drizzle/0019_*.sql`、`drizzle/meta/`
  - 驗證：PGlite 跑 0000–0019：學生、老師 × 合格上架＋公開都有一筆有效；待審上架的沒有；只有管理員角色的沒有；退回、下架、刪除的沒有；有作答的那筆 `acquired_at` 是最早開始時間；整段再跑一次筆數不變。**不跑 `pnpm db:migrate`**
  - 對應：AC-2
- [ ] T5：`GrantHoldings`＋DI＋env
  - 影響：`src/application/collection/grantHoldings.ts`(+test)、`src/infrastructure/di/examSetContainer.ts`、`src/infrastructure/config/env.ts`、`vitest.setup.ts`、`.github/workflows/ci.yml`、`Dockerfile`、`.env.example`、`docs/deploy-cloud-run.md`
  - 驗證：新學生第一次看拿 N 份 `signup`、再看不多拿；隔週看拿 1 份 `weekly`、同週再看不多拿；跳過幾週不累積；池子空不寫、同週上架新考卷後再看拿到；有 legacy 的舊會員不拿 signup、但拿 weekly；老師不拿；`pnpm build` 佔位值齊全
  - 對應：AC-4
- [ ] T6：能不能考走擁有
  - 影響：`src/application/exam/startExam.ts`（拿掉寫 legacy、改判斷）、`openExam.ts`、`listAvailableExams.ts`、`dashboard/studentDashboard.ts`；既有測試補擁有資料
  - 驗證：學生沒擁有：清單沒有、`OpenExam` 回 `notFound`（跟不存在的編號回應相同）、`StartExam` 回 `not_available`；擁有待審的能考；退回後不能開新的、進行中的能續交；老師能考合格的全部；開考不再寫擁有；總覽推薦、未考張數只算擁有的；`nextGrant`
  - 對應：AC-1、AC-5、AC-6、AC-7
- [ ] T7：畫面＋翻譯
  - 影響：`src/presentation/components/dashboard/StudentDashboard.tsx`(+test)、`messages/zh-TW.json`、`messages/en.json`
  - 驗證：翻譯 key 一致測試、`i18nRules.test.ts` 通過；`StudentDashboard.test.tsx` 補兩種提示；Marsen 本機 3100 切到分支自己點（手機寬度看總覽提示）
  - 對應：AC-6、AC-7
- [ ] T8：驗收＋權限檢查
  - 驗證：`pnpm lint`、`pnpm type-check`、`pnpm test`、`pnpm build`、`pnpm format:check` 都過；`pnpm feature-map` 重產；`gh pr checks` 綠；`/flow:review` 做權限檢查
  - 對應：—（驗收關卡）

- [ ] T9：新考卷通知、「新」標籤（驗收中追加，AC-8）
  - 影響：見 5.5 分層；`drizzle/0020_holding_notified_at.sql`；`messages/*.json` 的 `newExams`
  - 驗證：domain `newExamsOf`、application `GetNewExams`／`MarkNewExamsSeen`、兩版 repository 共用案例（PGlite）、`NewExamsBell.test.tsx`（紅點、不自動跳出、面板連結、手機 44px、英文單複數）、`ExamList.test.tsx`（「新」）；Marsen 本機 3100 自己點
  - 對應：AC-8

### 產出前對照

- 未被任務負責的 AC：無（AC-1：T1、T6；AC-2：T4；AC-3：T2、T3；AC-4：T2、T3、T5；AC-5：T1、T3、T6；AC-6：T6、T7；AC-7：T6、T7）
- 對不到 AC 的任務：T8 是驗收關卡；T3 的 PGlite devDependency 是為了驗證單句 SQL 的冪等與池子條件（AC-3、AC-5）

## 決定紀錄

Marsen 定案（#370 留言 2026-12-15，第 1～9 點）：交卷不送；註冊 3 份＋每週 1 份；上架不等審、不標示；成績不重算；不累積；擁有全部這週不送；不顯示剩幾份；圖鑑、碎片、通知信不在這次。

團隊自定（不需 Marsen 決定）：

- 一週＝台灣時間星期一 00:00 起，全站一致（3.2）
- 註冊那週不另送每週那一份，下週才開始（3 份已經是那週的份）
- 觸發點＝會員看考卷清單、學生總覽時（3.2），註冊送也掛在這裡（補發、空窗都自動處理）
- 擁有全部時鍵沒用掉，同週上架新考卷、再來看就拿到（比「下週」早，不另存狀態）
- 老師退回的拿出池子、擁有的人不能開新的一場，擁有不收回、不補償（2.2）
- `canTake` 第三參數 `holds: boolean` 必填；老師只考合格的
- 隨機挑＋寫入是一句 `INSERT … SELECT … ON CONFLICT DO NOTHING`；冪等索引本步加
- 公開考卷不在可解鎖池；legacy 補發含公開考卷、含老師，不含待審
- 一次上線（空窗影響見 4.3）

驗收中追加（AC-8，5.5）團隊自定：

- 「新」＝規則送的、還沒開考（有作答就算，含還沒交卷）、考得到；不另存狀態
- 「看過」記在擁有那一列的 `notified_at`（新欄位，可空，舊版相容）；點開面板就記，不是關掉才記
- 紅點數字＝沒看過的份數；面板列全部「新」的，N＞1 逐份列、各自直接連到考卷頁
- 鈴鐺只給學生；瀏覽器端每次換頁用 server action 拿一次（版面跟頁面平行畫、client 換頁版面不重畫）
- 只做站內紅點，通知信仍不在範圍
