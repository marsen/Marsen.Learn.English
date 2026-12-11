import { isPastDeadline } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { AnswerKeyUnusableError, handIn } from "./handIn";

/**
 * 結算過期沒交的作答（#293）：超過期限還沒交卷的，當白卷 0 分交掉，交卷時間記期限時間。
 * 不排程，讀到時才結算：開始新考試、看考試紀錄、看學生總覽時先跑一次。
 * 題組下架、刪除（刪除標記）照樣結算（#345）；資料庫裡真的沒有這套題（舊版程式真刪的）沒有錄音長度可算，維持原狀。
 * 答案卡無法批改的記 log 跳過，不讓整頁失敗。
 * 回傳結算了幾筆。
 */
export class SettleOverdueAttempts {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(owner: {
    accountId: string | null;
    guestId: string | null;
  }): Promise<number> {
    const pending = await this.attempts.listUnsubmittedByOwner(owner);
    if (pending.length === 0) return 0;
    const now = this.now();
    let settled = 0;
    for (const attempt of pending) {
      const set = await this.sets.findForAttempt(attempt.setId);
      if (!set || !isPastDeadline(attempt.startedAt, set.timing.totalSeconds, now))
        continue;
      try {
        if (
          (await handIn(this.sets, this.attempts, attempt, {}, now)) === "submitted_blank"
        )
          settled += 1;
      } catch (e) {
        if (!(e instanceof AnswerKeyUnusableError)) throw e;
        console.error(
          `[settleOverdueAttempts] 作答 ${attempt.id} 沒有結算：${e.message}`,
        );
      }
    }
    return settled;
  }
}
