import { isInProgress, ownsAttempt } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import { canTake, seesUnlisted } from "@/domain/examSet/access";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { ownerOf, rolesOf, type ExamTaker } from "@/application/shared/actor";
import type { AvailableExam } from "./examResult";
import { toAvailableExam } from "./listAvailableExams";

/**
 * 打開考卷頁的結果：
 * - ok：canStart＝能開始新的一場；false＝不能開始，但這個人在這套題有一場還在考的作答（#345），
 *   頁面只讓瀏覽器用暫存的答案把那一場交掉（續交），不顯示開始
 * - login：路人開的不是公開考卷（含不存在的編號）→ 先去登入，登入後回來再判斷
 * - unlisted：看得到題組清單的人（老師、管理員，seesUnlisted）打開下架的考卷 → 考卷頁明講下架了不能考
 * - missing：老師、管理員（seesUnlisted）打開不存在或已刪除的 → 考卷頁明講沒有這個編號（他們在題組清單本來就看得到全部）
 * - notFound：登入了但不能考（不存在、沒開放、沒擁有、只有管理員身分…）→ 考卷頁說「不能考」，不分是哪一種
 */
export type OpenExamResult =
  | { ok: true; exam: AvailableExam; canStart: boolean }
  | { ok: false; reason: "login" | "unlisted" | "missing" | "notFound" };

/** 打開考卷頁：能不能看只在這裡判斷（#335）。 */
export class OpenExam {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly holdings: HoldingRepository,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: ExamTaker & { setId: string }): Promise<OpenExamResult> {
    if (!input.actor) {
      // 路人只看得到唯一的公開考卷；不用編號查資料庫，存不存在都看不出來
      const trial = await this.sets.findPublic();
      if (trial && trial.setId === input.setId && canTake([], trial, false))
        return { ok: true, exam: toAvailableExam(trial), canStart: true };
      return (await this.resumable(input)) ?? { ok: false, reason: "login" };
    }
    const [set, owned] = await Promise.all([
      this.sets.findById(input.setId),
      this.holdings.activeSetIds(input.actor.id),
    ]);
    const roles = rolesOf(input.actor);
    if (set && canTake(roles, set, owned.has(input.setId)))
      return { ok: true, exam: toAvailableExam(set), canStart: true };
    const resumable = await this.resumable(input);
    if (resumable) return resumable;
    if (set && !set.deletedAt && set.access === "unlisted" && seesUnlisted(roles))
      return { ok: false, reason: "unlisted" };
    if ((!set || set.deletedAt) && seesUnlisted(roles))
      return { ok: false, reason: "missing" };
    return { ok: false, reason: "notFound" };
  }

  /**
   * 開始後題組被下架或刪除：自己在這套題還有一場在考（沒交卷、期限內）就讓頁面續交（開始考了就一定考得完）。
   * 只看自己的作答，別人的作答、別的題組都看不到。
   */
  private async resumable(
    input: ExamTaker & { setId: string },
  ): Promise<OpenExamResult | null> {
    const owner = ownerOf(input);
    if (!owner.accountId && !owner.guestId) return null;
    const mine = (await this.attempts.listUnsubmittedByOwner(owner)).filter(
      (a) => a.setId === input.setId && ownsAttempt(a, owner),
    );
    if (mine.length === 0) return null;
    const set = await this.sets.findForAttempt(input.setId);
    if (!set) return null;
    const now = this.now();
    if (!mine.some((a) => isInProgress(a, set.timing.totalSeconds, now))) return null;
    return { ok: true, exam: toAvailableExam(set), canStart: false };
  }
}
