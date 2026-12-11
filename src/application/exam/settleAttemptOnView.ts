import { can } from "@/domain/account/permission";
import { isPastDeadline, ownsAttempt } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { ownerOf, rolesOf, type ExamTaker } from "@/application/shared/actor";
import { AnswerKeyUnusableError, handIn } from "./handIn";

/** 打開成績頁時，這次作答該怎麼處理 */
export type ResultLanding =
  /** 有成績可看。late＝這次打開才把過期沒交的作答結算成白卷 */
  | { kind: "result"; late: boolean }
  /** 期限內還沒交：回考試頁，由瀏覽器用暫存的答案交卷再進成績頁（#285 的續交） */
  | { kind: "resume"; setId: string }
  /** 不存在、不是你的、沒有看成績的權限：一律同一個回應，不透露作答存不存在 */
  | { kind: "notFound" };

/**
 * 打開成績頁是一個結算時機（#344，規則同 #293）：自己的作答還沒交卷時，
 * - 超過期限：當場結算成白卷 0 分，照樣看成績
 * - 期限內：暫存的答案只在瀏覽器，伺服器拿不到，所以帶回考試頁用現有的續交流程交卷
 * 題組下架、刪除（刪除標記）照樣處理（#345）；資料庫裡真的沒有這套題或答案卡壞了結算不了：維持原狀，回 result 由成績頁照「看不到」處理。
 */
export class SettleAttemptOnView {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: ExamTaker & { attemptId: string }): Promise<ResultLanding> {
    if (!can(rolesOf(input.actor), "viewResult")) return { kind: "notFound" };
    const attempt = await this.attempts.findById(input.attemptId);
    if (!attempt || !ownsAttempt(attempt, ownerOf(input))) return { kind: "notFound" };
    if (attempt.submittedAt) return { kind: "result", late: false };

    const set = await this.sets.findForAttempt(attempt.setId);
    if (!set) return { kind: "result", late: false };
    const now = this.now();
    if (!isPastDeadline(attempt.startedAt, set.timing.totalSeconds, now))
      return { kind: "resume", setId: attempt.setId };
    try {
      const r = await handIn(this.sets, this.attempts, attempt, {}, now);
      return { kind: "result", late: r === "submitted_blank" };
    } catch (e) {
      if (!(e instanceof AnswerKeyUnusableError)) throw e;
      console.error(`[settleAttemptOnView] 作答 ${attempt.id} 沒有結算：${e.message}`);
      return { kind: "result", late: false };
    }
  }
}
