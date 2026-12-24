import {
  pgTable,
  uuid,
  text,
  timestamp,
  primaryKey,
  integer,
  jsonb,
  index,
  uniqueIndex,
} from "drizzle-orm/pg-core";
import { sql } from "drizzle-orm";
import type { JsonObject, PublicTiming, Transcript } from "@/domain/examSet/examSet";
import type { AiNoteAction, ItemVerdict, ReviewNote } from "@/domain/examSet/review";
import type { QuestionResult } from "@/domain/exam/grading";

/** 帳號。以 email 識別（存正規化後的小寫）。 */
export const accounts = pgTable("accounts", {
  id: uuid("id").defaultRandom().primaryKey(),
  email: text("email").notNull().unique(),
  createdAt: timestamp("created_at", { withTimezone: true }).defaultNow().notNull(),
});

/** 帳號角色：一個帳號可以有多筆（例如 管理員＋老師）。 */
export const accountRoles = pgTable(
  "account_roles",
  {
    accountId: uuid("account_id")
      .notNull()
      .references(() => accounts.id, { onDelete: "cascade" }),
    role: text("role").notNull(), // 'admin' | 'teacher' | 'student'
    createdAt: timestamp("created_at", { withTimezone: true }).defaultNow().notNull(),
  },
  (t) => [primaryKey({ columns: [t.accountId, t.role] })],
);

/** 一次性登入碼。只存雜湊；用過就標 used_at。 */
export const loginTokens = pgTable("login_tokens", {
  tokenHash: text("token_hash").primaryKey(),
  // email＋6 位數登入碼的雜湊；舊版登入連結留下的資料為 null
  codeHash: text("code_hash"),
  email: text("email").notNull(),
  expiresAt: timestamp("expires_at", { withTimezone: true }).notNull(),
  usedAt: timestamp("used_at", { withTimezone: true }),
  createdAt: timestamp("created_at", { withTimezone: true }).defaultNow().notNull(),
  // 登入碼輸錯幾次（錯 3 次作廢）
  failedAttempts: integer("failed_attempts").default(0).notNull(),
  // 申請登入碼的瀏覽器（路人識別的雜湊）：登入後把路人作答移過去
  guestId: text("guest_id"),
  // 申請者 IP 的雜湊（不存原 IP）：限制同一個 IP 的寄送次數
  ipHash: text("ip_hash"),
});

/** 題組（考生看得到的部分）。不含答案、不含逐字稿。 */
export const examSets = pgTable("exam_sets", {
  setId: text("set_id").primaryKey(),
  title: text("title").notNull(),
  topic: text("topic").notNull(),
  questionCount: integer("question_count").notNull(),
  paper: jsonb("paper").$type<JsonObject>().notNull(),
  timing: jsonb("timing").$type<PublicTiming>().notNull(),
  audioKey: text("audio_key").notNull(),
  aiVerdict: text("ai_verdict").notNull(), // 'pass' | 'needs_human'
  // set.json 小版號：0＝2.0（沒有逐字稿）、1＝2.1（有逐字稿）。既有資料由 migration 依逐字稿回填
  schemaMinor: integer("schema_minor").notNull().default(0),
  status: text("status").notNull(), // 'pending_review' | 'approved' | 'rejected'
  access: text("access").notNull().default("members"), // 'public' | 'members' | 'unlisted'
  uploadedBy: uuid("uploaded_by")
    .notNull()
    .references(() => accounts.id),
  uploadedAt: timestamp("uploaded_at", { withTimezone: true }).notNull(),
  // 刪除標記（#345）：有值＝已刪除，清單看不到、不能再開始考；已開始的作答照樣讀得到題目、答案卡、錄音
  deletedAt: timestamp("deleted_at", { withTimezone: true }),
  // 下架時間（#364）：從上架改成下架那一刻；下架滿 1 小時才能同編號覆蓋。上架中、新上傳、#364 之前下架的是 null
  unlistedAt: timestamp("unlisted_at", { withTimezone: true }),
});

/** 題組私密部分：標準答案與製作紀錄。只由伺服器讀取。 */
export const examSetPrivates = pgTable("exam_set_privates", {
  setId: text("set_id")
    .primaryKey()
    .references(() => examSets.setId, { onDelete: "cascade" }),
  answers: jsonb("answers").$type<JsonObject>().notNull(),
  provenance: jsonb("provenance").$type<JsonObject>().notNull(),
  // 逐字稿與每題答案的出處（set.json 2.1 起）；更早打包的題組是 null
  transcript: jsonb("transcript").$type<Transcript>(),
});

/** 老師審稿：一套題只留最新一次（以最後一次為準）。 */
export const examSetReviews = pgTable("exam_set_reviews", {
  setId: text("set_id")
    .primaryKey()
    .references(() => examSets.setId, { onDelete: "cascade" }),
  reviewerId: uuid("reviewer_id")
    .notNull()
    .references(() => accounts.id),
  decision: text("decision").notNull(), // 'approved' | 'rejected'
  comment: text("comment"),
  // 老師的意見（每題的、整段的、整套的）；舊審稿是 null，讀的時候從舊欄位轉
  notes: jsonb("notes").$type<ReviewNote[]>(),
  // 老師對 AI 意見的處理（保留的不記）；舊審稿是 null
  aiActions: jsonb("ai_actions").$type<AiNoteAction[]>(),
  // 每一題、整套的判定（全部 OK 才合格）；舊審稿是 null
  verdicts: jsonb("verdicts").$type<ItemVerdict[]>(),
  reviewedAt: timestamp("reviewed_at", { withTimezone: true }).notNull(),
});

/**
 * 審稿紀錄：每送出一次審稿就記一筆（算老師費用用）。
 * set_id 不設外鍵，題組刪掉後紀錄還在；題組名稱記當時的。
 */
export const examReviewLog = pgTable(
  "exam_review_log",
  {
    id: uuid("id").defaultRandom().primaryKey(),
    setId: text("set_id").notNull(),
    setTitle: text("set_title").notNull(),
    reviewerId: uuid("reviewer_id")
      .notNull()
      .references(() => accounts.id),
    decision: text("decision").notNull(), // 'approved' | 'rejected'
    reviewedAt: timestamp("reviewed_at", { withTimezone: true }).notNull(),
  },
  (t) => [index("exam_review_log_reviewed_at_idx").on(t.reviewedAt)],
);

/**
 * 作答。路人的作答 account_id 為空。
 * set_id 不設外鍵：題組刪掉後作答還在（分數、每題對錯都存在 results，不靠題組）。
 */
export const examAttempts = pgTable("exam_attempts", {
  id: uuid("id").defaultRandom().primaryKey(),
  setId: text("set_id").notNull(),
  accountId: uuid("account_id").references(() => accounts.id, { onDelete: "set null" }),
  // 路人作答的瀏覽器識別（雜湊）；登入後清掉、改填 account_id
  guestId: text("guest_id"),
  answers: jsonb("answers").$type<Record<string, string>>(),
  score: integer("score"),
  total: integer("total"),
  results: jsonb("results").$type<QuestionResult[]>(),
  startedAt: timestamp("started_at", { withTimezone: true }).notNull(),
  submittedAt: timestamp("submitted_at", { withTimezone: true }),
});

/**
 * 擁有（#368）：某帳號在一段時間內擁有某題組（整份或其中一段）。
 * 放掉只填 released_at，不刪資料列；同一 (帳號, 題組, 範圍) 只能有一筆有效（released_at 是 null）。
 * set_id 不設外鍵：題組刪掉、覆蓋後資料列還在（跟作答一樣）。
 */
export const examSetHoldings = pgTable(
  "exam_set_holdings",
  {
    id: uuid("id").defaultRandom().primaryKey(),
    accountId: uuid("account_id")
      .notNull()
      .references(() => accounts.id, { onDelete: "cascade" }),
    setId: text("set_id").notNull(),
    scope: text("scope").notNull(), // 'full' | 's1' | 's2' | 's3' | 's4'
    // 'legacy' | 'trial' | 發放規則 id（'signup' | 'weekly'，#370；'perfect'，#381；'invited' | 'invite'，#354）
    source: text("source").notNull(),
    // 這次發放的冪等鍵（事件鍵＋第幾份）；legacy、trial 是 null
    sourceRef: text("source_ref"),
    acquiredAt: timestamp("acquired_at", { withTimezone: true }).notNull(),
    // 放掉的時間（送出、交換掉…）；null＝有效
    releasedAt: timestamp("released_at", { withTimezone: true }),
    // 可用次數；null＝不限
    maxUses: integer("max_uses"),
    // 新考卷通知看過的時間（#370 追加：頂列紅點點開就記）；null＝還沒看過。只對發放規則送的有意義
    notifiedAt: timestamp("notified_at", { withTimezone: true }),
  },
  (t) => [
    uniqueIndex("exam_set_holdings_active_uq")
      .on(t.accountId, t.setId, t.scope)
      .where(sql`${t.releasedAt} IS NULL`),
    // 發放規則的冪等鍵（#370）：同一個帳號、規則、事件鍵＋第幾份只給一次
    uniqueIndex("exam_set_holdings_grant_uq")
      .on(t.accountId, t.source, t.sourceRef)
      .where(sql`${t.sourceRef} IS NOT NULL`),
  ],
);

/**
 * 邀請碼（#354）：每個學生一個沒撤銷的碼，放在邀請連結裡。
 * 是公開識別、不是憑證，所以明文存（要能再顯示給本人）。撤銷只填 revoked_at（目前沒有撤銷的畫面）。
 */
export const inviteCodes = pgTable(
  "invite_codes",
  {
    code: text("code").primaryKey(),
    accountId: uuid("account_id")
      .notNull()
      .references(() => accounts.id, { onDelete: "cascade" }),
    createdAt: timestamp("created_at", { withTimezone: true }).notNull(),
    revokedAt: timestamp("revoked_at", { withTimezone: true }),
  },
  (t) => [
    uniqueIndex("invite_codes_active_uq")
      .on(t.accountId)
      .where(sql`${t.revokedAt} IS NULL`),
  ],
);

/**
 * 邀請紀錄（#354）：新帳號透過誰的連結註冊。主鍵是被邀請的人，一個人最多一筆。
 * code 不設外鍵，只當紀錄。
 */
export const invitations = pgTable(
  "invitations",
  {
    inviteeId: uuid("invitee_id")
      .primaryKey()
      .references(() => accounts.id, { onDelete: "cascade" }),
    inviterId: uuid("inviter_id")
      .notNull()
      .references(() => accounts.id, { onDelete: "cascade" }),
    code: text("code").notNull(),
    createdAt: timestamp("created_at", { withTimezone: true }).notNull(),
  },
  (t) => [index("invitations_inviter_id_idx").on(t.inviterId)],
);

/**
 * 每月統計（#402）：有這個月的一列＝這個月已月結，之後不再改。月份照台灣時區切。
 * 只存數字，不放 email、IP、瀏覽器代碼、帳號編號（明細到期會刪，這裡一直留著）。
 */
export const statsMonthly = pgTable("stats_monthly", {
  month: text("month").primaryKey(), // YYYY-MM
  // 路人用了幾個不同的瀏覽器（全站；不能跨考卷相加，所以不放在下面那張）
  guestBrowsers: integer("guest_browsers").notNull(),
  loginSent: integer("login_sent").notNull(),
  loginUsed: integer("login_used").notNull(),
  closedAt: timestamp("closed_at", { withTimezone: true }).notNull(),
});

/** 每月、每份考卷的路人統計（#402）。set_id 不設外鍵，跟作答一樣。 */
export const statsMonthlySets = pgTable(
  "stats_monthly_sets",
  {
    month: text("month")
      .notNull()
      .references(() => statsMonthly.month),
    setId: text("set_id").notNull(),
    guestStarted: integer("guest_started").notNull(),
    guestSubmitted: integer("guest_submitted").notNull(),
    // 平均得分率＝score_sum ÷ total_sum（只算交卷的）
    scoreSum: integer("score_sum").notNull(),
    totalSum: integer("total_sum").notNull(),
    perfect: integer("perfect").notNull(),
  },
  (t) => [primaryKey({ columns: [t.month, t.setId] })],
);
