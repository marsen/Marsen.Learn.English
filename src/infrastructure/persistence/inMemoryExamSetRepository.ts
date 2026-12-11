import { schemaVersionOf } from "@/domain/examSet/bundle";
import { isFullExamPaper } from "@/domain/examSet/fullExam";
import type {
  DeletedExamSet,
  ExamAccess,
  ExamSet,
  ExamSetPrivate,
} from "@/domain/examSet/examSet";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import {
  matchesFilter,
  type ExamSetFilter,
  type ExamSetSummary,
} from "@/domain/examSet/examSetFilter";
import {
  statusAfter,
  type ReviewRecord,
  type TeacherReview,
} from "@/domain/examSet/review";

/** 記憶體版題組 repository（只給測試用；網站本身一律用資料庫）。 */
export class InMemoryExamSetRepository implements ExamSetRepository {
  private readonly sets = new Map<string, ExamSet>();
  private readonly privates = new Map<string, ExamSetPrivate>();
  private readonly reviews = new Map<string, TeacherReview>();
  private readonly records: ReviewRecord[] = [];

  /** 沒有刪除標記的（一般查詢都要過這一關） */
  private live(setId: string): ExamSet | undefined {
    const s = this.sets.get(setId);
    return s && !s.deletedAt ? s : undefined;
  }

  async exists(setId: string): Promise<boolean> {
    return this.live(setId) !== undefined;
  }

  async idTaken(setId: string): Promise<boolean> {
    return this.sets.has(setId);
  }

  async save(set: ExamSet, secret: ExamSetPrivate): Promise<void> {
    this.sets.set(set.setId, structuredClone(set));
    this.privates.set(secret.setId, structuredClone(secret));
  }

  async list(): Promise<ExamSet[]> {
    return [...this.sets.values()]
      .filter((s) => !s.deletedAt)
      .sort((a, b) => b.uploadedAt.getTime() - a.uploadedAt.getTime())
      .map((s) => structuredClone(s));
  }

  async listSummaries(filter: ExamSetFilter): Promise<ExamSetSummary[]> {
    return (await this.list())
      .filter((s) => matchesFilter(s, filter))
      .map(
        ({
          setId,
          title,
          topic,
          questionCount,
          aiVerdict,
          schemaMinor,
          status,
          access,
          unlistedAt,
          uploadedAt,
          paper,
        }) => ({
          schemaVersion: schemaVersionOf(isFullExamPaper(paper)),
          setId,
          title,
          topic,
          questionCount,
          aiVerdict,
          schemaMinor,
          status,
          access,
          unlistedAt,
          uploadedAt,
        }),
      );
  }

  async listDeleted(): Promise<DeletedExamSet[]> {
    return [...this.sets.values()]
      .flatMap(({ setId, title, topic, deletedAt }) =>
        deletedAt ? [{ setId, title, topic, deletedAt: new Date(deletedAt) }] : [],
      )
      .sort((a, b) => b.deletedAt.getTime() - a.deletedAt.getTime());
  }

  async findById(setId: string): Promise<ExamSet | null> {
    const s = this.live(setId);
    return s ? structuredClone(s) : null;
  }

  async findForAttempt(setId: string): Promise<ExamSet | null> {
    const s = this.sets.get(setId);
    return s ? structuredClone(s) : null;
  }

  async findManyForAttempts(setIds: string[]): Promise<ExamSet[]> {
    return [...new Set(setIds)].flatMap((id) => {
      const s = this.sets.get(id);
      return s ? [structuredClone(s)] : [];
    });
  }

  async findPrivate(setId: string): Promise<ExamSetPrivate | null> {
    const p = this.privates.get(setId);
    return p ? structuredClone(p) : null;
  }

  async findReview(setId: string): Promise<TeacherReview | null> {
    const r = this.reviews.get(setId);
    return r ? structuredClone(r) : null;
  }

  async saveReview(review: TeacherReview): Promise<void> {
    const set = this.sets.get(review.setId);
    if (!set) throw new Error(`沒有題組 ${review.setId}`);
    this.reviews.set(review.setId, structuredClone(review));
    this.records.push({
      setId: review.setId,
      setTitle: set.title,
      reviewerId: review.reviewerId,
      decision: review.decision,
      reviewedAt: review.reviewedAt,
    });
    set.status = statusAfter(review.decision);
  }

  async setAccess(
    setId: string,
    access: ExamAccess,
    unlistedAt: Date | null,
  ): Promise<void> {
    const set = this.live(setId);
    if (!set) return;
    if (access === "public")
      for (const other of this.sets.values())
        if (other.access === "public") {
          other.access = "members";
          other.unlistedAt = null;
        }
    set.access = access;
    set.unlistedAt = unlistedAt ? new Date(unlistedAt) : null;
  }

  async replace(
    set: ExamSet,
    secret: ExamSetPrivate,
    expectedUnlistedAt: Date | null,
  ): Promise<boolean> {
    const current = this.live(set.setId);
    if (
      !current ||
      current.access !== "unlisted" ||
      (current.unlistedAt?.getTime() ?? null) !== (expectedUnlistedAt?.getTime() ?? null)
    )
      return false;
    this.sets.set(set.setId, structuredClone(set));
    this.privates.set(secret.setId, structuredClone(secret));
    this.reviews.delete(set.setId);
    return true;
  }

  async findPublic(): Promise<ExamSet | null> {
    return (await this.list()).find((s) => s.access === "public") ?? null;
  }

  /** 測試用：直接換掉資料（模擬舊資料、壞掉的答案卡） */
  putForTest(set: ExamSet, secret: ExamSetPrivate): void {
    this.sets.set(set.setId, structuredClone(set));
    this.privates.set(secret.setId, structuredClone(secret));
  }

  /** 測試用：整列真的刪掉（模擬舊版程式刪除的題組） */
  removeForTest(setId: string): void {
    this.sets.delete(setId);
    this.privates.delete(setId);
    this.reviews.delete(setId);
  }

  /** 測試用：取私密部分 */
  privateOf(setId: string): ExamSetPrivate | undefined {
    return this.privates.get(setId);
  }

  async countReviewsBy(reviewerId: string, since: Date): Promise<number> {
    const setIds = this.records
      .filter((r) => r.reviewerId === reviewerId && r.reviewedAt >= since)
      .map((r) => r.setId);
    return new Set(setIds).size;
  }

  async listReviewRecords(from: Date, to: Date): Promise<ReviewRecord[]> {
    // 先反過來：同一毫秒的紀錄也是後記的在前
    return [...this.records]
      .reverse()
      .filter((r) => r.reviewedAt >= from && r.reviewedAt < to)
      .sort((a, b) => b.reviewedAt.getTime() - a.reviewedAt.getTime())
      .map((r) => structuredClone(r));
  }

  async markDeleted(setId: string, at: Date): Promise<void> {
    const set = this.live(setId);
    if (!set) return;
    set.deletedAt = new Date(at);
    set.access = "unlisted";
  }
}
