import { ownsAttempt } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { ownerOf, type ExamTaker } from "@/application/shared/actor";
import type { SubmitExamResult } from "./examResult";
import { handIn } from "./handIn";

/**
 * 交卷：存下答案（只收這張考卷的題號）並在伺服器端批改。一次作答只能交一次。
 * 標準答案只在伺服器上用，不會送到考生的瀏覽器。
 * 超過期限（開始時間＋錄音長度＋10 分鐘）才交：當白卷 0 分，overdue 為 true（#293）。
 */
export class SubmitExam {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(
    input: ExamTaker & { attemptId: string; answers: Record<string, unknown> },
  ): Promise<SubmitExamResult> {
    const attempt = await this.attempts.findById(input.attemptId);
    if (!attempt || !ownsAttempt(attempt, ownerOf(input)))
      return { ok: false, reason: "not_found" };
    if (attempt.submittedAt) return { ok: false, reason: "already_submitted" };

    const r = await handIn(this.sets, this.attempts, attempt, input.answers, this.now());
    if (r === null) return { ok: false, reason: "not_found" };
    if (r === "already_submitted") return { ok: false, reason: "already_submitted" };
    return { ok: true, attemptId: attempt.id, overdue: r === "submitted_blank" };
  }
}
