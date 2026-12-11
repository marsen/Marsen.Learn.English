import {
  and,
  countDistinct,
  desc,
  eq,
  exists,
  gte,
  ilike,
  inArray,
  isNotNull,
  isNull,
  lt,
  ne,
  or,
  sql,
  type SQL,
} from "drizzle-orm";
import {
  isExamAccess,
  isExamSetStatus,
  type DeletedExamSet,
  type ExamAccess,
  type ExamSet,
  type ExamSetPrivate,
} from "@/domain/examSet/examSet";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import type { ExamSetFilter, ExamSetSummary } from "@/domain/examSet/examSetFilter";
import { isAiVerdict, schemaVersionOf } from "@/domain/examSet/bundle";
import {
  isReviewDecision,
  statusAfter,
  type ReviewRecord,
  type TeacherReview,
} from "@/domain/examSet/review";
import { createDb, type Db } from "@/infrastructure/db/client";
import { isUuid } from "./uuid";
import {
  examReviewLog,
  examSetPrivates,
  examSetReviews,
  examSets,
} from "@/infrastructure/db/schema";

type Row = typeof examSets.$inferSelect;
type Codes = Pick<Row, "aiVerdict" | "status" | "access">;

/** 資料庫裡的代碼字串 → domain 型別；不認得的值給保守的預設 */
function withCodes<T extends Codes>(row: T) {
  return {
    ...row,
    aiVerdict: isAiVerdict(row.aiVerdict) ? row.aiVerdict : ("needs_human" as const),
    status: isExamSetStatus(row.status) ? row.status : ("pending_review" as const),
    access: isExamAccess(row.access) ? row.access : ("members" as const),
  };
}

function toDomain(row: Row): ExamSet {
  return withCodes(row);
}

/** 沒有刪除標記（一般查詢都要帶） */
const notDeleted = isNull(examSets.deletedAt);

export class DrizzleExamSetRepository implements ExamSetRepository {
  constructor(private readonly db: Db = createDb()) {}

  async exists(setId: string): Promise<boolean> {
    return (await this.findById(setId)) !== null;
  }

  async idTaken(setId: string): Promise<boolean> {
    const [row] = await this.db
      .select({ setId: examSets.setId })
      .from(examSets)
      .where(eq(examSets.setId, setId))
      .limit(1);
    return row !== undefined;
  }

  async save(set: ExamSet, secret: ExamSetPrivate): Promise<void> {
    // batch 在 Neon 上是同一個交易：兩張表一起成功或一起失敗
    await this.db.batch([
      this.db.insert(examSets).values(set),
      this.db.insert(examSetPrivates).values(secret),
    ]);
  }

  async list(): Promise<ExamSet[]> {
    const rows = await this.db
      .select()
      .from(examSets)
      .where(notDeleted)
      .orderBy(desc(examSets.uploadedAt));
    return rows.map(toDomain);
  }

  async listDeleted(): Promise<DeletedExamSet[]> {
    const rows = await this.db
      .select({
        setId: examSets.setId,
        title: examSets.title,
        topic: examSets.topic,
        deletedAt: examSets.deletedAt,
      })
      .from(examSets)
      .where(isNotNull(examSets.deletedAt))
      .orderBy(desc(examSets.deletedAt));
    return rows.flatMap(({ deletedAt, ...r }) =>
      deletedAt ? [{ ...r, deletedAt }] : [],
    );
  }

  async listSummaries(filter: ExamSetFilter): Promise<ExamSetSummary[]> {
    const where: SQL[] = [notDeleted];
    if (filter.status) where.push(eq(examSets.status, filter.status));
    if (filter.aiVerdict) where.push(eq(examSets.aiVerdict, filter.aiVerdict));
    if (filter.access) where.push(eq(examSets.access, filter.access));
    if (filter.keyword) {
      // LIKE 的萬用字元當一般字元比對
      const k = `%${filter.keyword.replace(/[\\%_]/g, "\\$&")}%`;
      const match = or(
        ilike(examSets.setId, k),
        ilike(examSets.title, k),
        ilike(examSets.topic, k),
      );
      if (match) where.push(match);
    }
    // 只選清單欄位，不撈題目卷、時間軸
    const rows = await this.db
      .select({
        setId: examSets.setId,
        title: examSets.title,
        topic: examSets.topic,
        questionCount: examSets.questionCount,
        aiVerdict: examSets.aiVerdict,
        schemaMinor: examSets.schemaMinor,
        status: examSets.status,
        access: examSets.access,
        unlistedAt: examSets.unlistedAt,
        uploadedAt: examSets.uploadedAt,
        // 完整考卷（3.0）的題目卷有 sections；只取判斷結果，不撈整份題目卷
        isFullExam: sql<boolean>`jsonb_typeof(${examSets.paper} -> 'sections') = 'array'`,
      })
      .from(examSets)
      .where(and(...where))
      .orderBy(desc(examSets.uploadedAt));
    return rows.map(({ isFullExam, ...row }) => ({
      ...withCodes(row),
      schemaVersion: schemaVersionOf(isFullExam === true),
    }));
  }

  async replace(
    set: ExamSet,
    secret: ExamSetPrivate,
    expectedUnlistedAt: Date | null,
  ): Promise<boolean> {
    const { setId, ...rest } = set;
    const secretRest = {
      answers: secret.answers,
      provenance: secret.provenance,
      transcript: secret.transcript,
    };
    // 檢查完到寫入之間被上架（又下架）就不寫：還是下架、下架時間沒變、沒有刪除
    const sameUnlisting = and(
      eq(examSets.setId, setId),
      eq(examSets.access, "unlisted"),
      expectedUnlistedAt
        ? eq(examSets.unlistedAt, expectedUnlistedAt)
        : isNull(examSets.unlistedAt),
      notDeleted,
    );
    // batch 在 Neon 上是同一個交易，一句一句照順序跑：題組改成功（上傳時間變成這次的）才換私密部分、
    // 清審稿意見（審稿紀錄 exam_review_log 保留）；題組沒改到，後面兩句也不會動
    const replaced = exists(
      this.db
        .select({ setId: examSets.setId })
        .from(examSets)
        .where(and(eq(examSets.setId, setId), eq(examSets.uploadedAt, set.uploadedAt))),
    );
    const [updated] = await this.db.batch([
      this.db
        .update(examSets)
        .set(rest)
        .where(sameUnlisting)
        .returning({ setId: examSets.setId }),
      this.db
        .update(examSetPrivates)
        .set(secretRest)
        .where(and(eq(examSetPrivates.setId, setId), replaced)),
      this.db
        .delete(examSetReviews)
        .where(and(eq(examSetReviews.setId, setId), replaced)),
    ]);
    return updated.length > 0;
  }

  async findById(setId: string): Promise<ExamSet | null> {
    const [row] = await this.db
      .select()
      .from(examSets)
      .where(and(eq(examSets.setId, setId), notDeleted))
      .limit(1);
    return row ? toDomain(row) : null;
  }

  async findForAttempt(setId: string): Promise<ExamSet | null> {
    const [row] = await this.db
      .select()
      .from(examSets)
      .where(eq(examSets.setId, setId))
      .limit(1);
    return row ? toDomain(row) : null;
  }

  async findManyForAttempts(setIds: string[]): Promise<ExamSet[]> {
    const ids = [...new Set(setIds)];
    if (ids.length === 0) return [];
    const rows = await this.db
      .select()
      .from(examSets)
      .where(inArray(examSets.setId, ids));
    return rows.map(toDomain);
  }

  async findPrivate(setId: string): Promise<ExamSetPrivate | null> {
    const [row] = await this.db
      .select()
      .from(examSetPrivates)
      .where(eq(examSetPrivates.setId, setId))
      .limit(1);
    return row ?? null;
  }

  async findReview(setId: string): Promise<TeacherReview | null> {
    const [row] = await this.db
      .select()
      .from(examSetReviews)
      .where(eq(examSetReviews.setId, setId))
      .limit(1);
    if (!row || !isReviewDecision(row.decision)) return null;
    return {
      setId: row.setId,
      reviewerId: row.reviewerId,
      decision: row.decision,
      comment: row.comment,
      // 舊審稿的錄音建議、每題建議已由 migration 0012 搬進 notes
      notes: row.notes ?? [],
      aiActions: row.aiActions ?? [],
      verdicts: row.verdicts ?? [],
      reviewedAt: row.reviewedAt,
    };
  }

  async saveReview(review: TeacherReview): Promise<void> {
    const { setId, ...rest } = review;
    const [set] = await this.db
      .select({ title: examSets.title })
      .from(examSets)
      .where(eq(examSets.setId, setId))
      .limit(1);
    if (!set) throw new Error(`沒有題組 ${setId}`);
    await this.db.batch([
      this.db
        .insert(examSetReviews)
        .values({ setId, ...rest })
        .onConflictDoUpdate({ target: examSetReviews.setId, set: rest }),
      this.db.insert(examReviewLog).values({
        setId,
        setTitle: set.title,
        reviewerId: review.reviewerId,
        decision: review.decision,
        reviewedAt: review.reviewedAt,
      }),
      this.db
        .update(examSets)
        .set({ status: statusAfter(review.decision) })
        .where(eq(examSets.setId, setId)),
    ]);
  }

  async setAccess(
    setId: string,
    access: ExamAccess,
    unlistedAt: Date | null,
  ): Promise<void> {
    const update = this.db
      .update(examSets)
      .set({ access, unlistedAt })
      .where(eq(examSets.setId, setId));
    if (access !== "public") {
      await update;
      return;
    }
    // batch 在 Neon 上是同一個交易：其他公開的改成上架，這張設成公開
    await this.db.batch([
      this.db
        .update(examSets)
        .set({ access: "members", unlistedAt: null })
        .where(and(eq(examSets.access, "public"), ne(examSets.setId, setId))),
      update,
    ]);
  }

  async findPublic(): Promise<ExamSet | null> {
    const [row] = await this.db
      .select()
      .from(examSets)
      .where(and(eq(examSets.access, "public"), notDeleted))
      .orderBy(desc(examSets.uploadedAt))
      .limit(1);
    return row ? toDomain(row) : null;
  }

  async countReviewsBy(reviewerId: string, since: Date): Promise<number> {
    if (!isUuid(reviewerId)) return 0;
    const [row] = await this.db
      .select({ n: countDistinct(examReviewLog.setId) })
      .from(examReviewLog)
      .where(
        and(
          eq(examReviewLog.reviewerId, reviewerId),
          gte(examReviewLog.reviewedAt, since),
        ),
      );
    return row?.n ?? 0;
  }

  async listReviewRecords(from: Date, to: Date): Promise<ReviewRecord[]> {
    const rows = await this.db
      .select({
        setId: examReviewLog.setId,
        setTitle: examReviewLog.setTitle,
        reviewerId: examReviewLog.reviewerId,
        decision: examReviewLog.decision,
        reviewedAt: examReviewLog.reviewedAt,
      })
      .from(examReviewLog)
      .where(and(gte(examReviewLog.reviewedAt, from), lt(examReviewLog.reviewedAt, to)))
      .orderBy(desc(examReviewLog.reviewedAt));
    return rows.flatMap(({ decision, ...r }) =>
      isReviewDecision(decision) ? [{ ...r, decision }] : [],
    );
  }

  async markDeleted(setId: string, at: Date): Promise<void> {
    // 只標記、不刪資料列：私密部分（答案卡）、審稿都留著，已開始的作答照樣交得了卷
    await this.db
      .update(examSets)
      .set({ deletedAt: at, access: "unlisted" })
      .where(and(eq(examSets.setId, setId), notDeleted));
  }
}
