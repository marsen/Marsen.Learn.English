import { ownsAttempt } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { ownerOf, type Actor, type ExamTaker } from "@/application/shared/actor";
import type { SubmitExamResult } from "./examResult";
import { handIn } from "./handIn";

/**
 * 交卷那一刻要做的獎勵判定（#381 第一次交卷 100% 送 1 份，RewardFirstPerfect）。
 * SubmitExam 只在這筆作答真的交出去（期限內、寫入成功）的那一次呼叫，所以一筆作答最多判一次。
 */
export interface HandInReward {
  execute(input: { actor: Actor; attemptId: string }): Promise<void>;
}

/**
 * 交卷：存下答案（只收這張考卷的題號）並在伺服器端批改。一次作答只能交一次。
 * 標準答案只在伺服器上用，不會送到考生的瀏覽器。
 * 超過期限（開始時間＋錄音長度＋10 分鐘）才交：當白卷 0 分，overdue 為 true（#293）。
 * 期限內交出去之後跑一次 reward（#381）；白卷不會全對，不跑。
 */
export class SubmitExam {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly now: () => Date = () => new Date(),
    private readonly reward: HandInReward | null = null,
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
    if (r === "submitted") await this.rewardOnce(input.actor, attempt.id);
    return { ok: true, attemptId: attempt.id, overdue: r === "submitted_blank" };
  }

  /**
   * 已定（#381）：發放失敗不能讓交卷失敗。交卷、成績這時已經存好，這裡是業務規則要求的隔離，不是怕當掉：
   * 例外記 log 後吞掉、回交卷成功。獎勵只在交卷那一刻判定（Marsen 2026-12-19 ③），失敗就是沒送，之後不補。
   */
  private async rewardOnce(actor: Actor, attemptId: string): Promise<void> {
    if (!this.reward) return;
    try {
      await this.reward.execute({ actor, attemptId });
    } catch (e) {
      console.error(
        `[submitExam] 作答 ${attemptId} 滿分送沒有完成（不補送）：${e instanceof Error ? e.message : String(e)}`,
      );
    }
  }
}
