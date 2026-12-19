import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import { perfectEventKey } from "@/domain/collection/grantRule";
import type { Actor } from "@/application/shared/actor";

/**
 * 成績頁要不要顯示「滿分！你得到一份新考卷」（#381）：只讀，不發放。
 * 發放只在交卷那一刻（RewardFirstPerfect）；這裡看那次有沒有真的送：
 * 冪等鍵那一筆存在，而且拿到時間＝這筆作答的交卷時間（重新整理、別的作答的成績頁都判得一樣）。
 * 只回有沒有送，不說是哪一份（AC-12）。
 */
export class PerfectGrantNotice {
  constructor(
    private readonly attempts: AttemptRepository,
    private readonly holdings: HoldingRepository,
  ) {}

  async execute(input: {
    actor: Actor;
    attemptId: string;
  }): Promise<{ granted: boolean }> {
    const none = { granted: false };
    const actor = input.actor;
    if (!actor) return none;
    const attempt = await this.attempts.findById(input.attemptId);
    if (!attempt || attempt.accountId !== actor.id || !attempt.submittedAt) return none;
    const grant = await this.holdings.findGrant(
      actor.id,
      "perfect",
      `${perfectEventKey(attempt.setId)}#1`,
    );
    return {
      granted:
        grant !== null && grant.acquiredAt.getTime() === attempt.submittedAt.getTime(),
    };
  }
}
