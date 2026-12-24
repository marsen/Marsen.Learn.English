import {
  STATS_TIME_ZONE,
  closableBefore,
  guestAttemptCutoff,
  loginTokenCutoff,
} from "@/domain/stats/monthlyStats";
import type { StatsRepository } from "@/domain/stats/statsRepository";
import { monthOf, monthRange, shiftMonth } from "@/application/shared/month";

export type CleanupStep = "closeMonths" | "loginTokens" | "guestAttempts";

export type CleanupResult = {
  /** 這次月結的月份，舊的在前 */
  closedMonths: string[];
  loginTokensDeleted: number;
  guestAttemptsDeleted: number;
};

/**
 * 月結到期的月份，再刪過期的明細（#402，部署後和每月排程執行）。
 * 任何一步丟錯就停在那裡：月結失敗就不刪；下次再跑會接著做，已月結的數字不變。
 */
export class RunStatsCleanup {
  constructor(private readonly stats: StatsRepository) {}

  async execute(input: {
    /** 整次只用這一個時間 */
    now: Date;
    /** 每一步開始前呼叫：出錯時才知道停在哪一步 */
    onStep?: (step: CleanupStep) => void;
  }): Promise<CleanupResult> {
    const { now, onStep } = input;
    onStep?.("closeMonths");
    const closedMonths = await this.closeDueMonths(now);
    onStep?.("loginTokens");
    const loginTokensDeleted = await this.stats.deleteLoginTokens(loginTokenCutoff(now));
    onStep?.("guestAttempts");
    const guestAttemptsDeleted = await this.stats.deleteGuestAttempts(
      guestAttemptCutoff(now),
    );
    return { closedMonths, loginTokensDeleted, guestAttemptsDeleted };
  }

  /** 最早有資料（或已月結）的月份 → 最後一個到期的月份；已月結的跳過，中間沒資料的寫 0 */
  private async closeDueMonths(now: Date): Promise<string[]> {
    const [earliest, alreadyClosed] = await Promise.all([
      this.stats.earliestRecordAt(),
      this.stats.closedMonths(),
    ]);
    const candidates = [
      ...(earliest ? [monthOf(earliest, STATS_TIME_ZONE)] : []),
      ...alreadyClosed,
    ].sort();
    if (candidates.length === 0) return [];

    const skip = new Set(alreadyClosed);
    const deadline = closableBefore(now);
    const closed: string[] = [];
    for (let month = candidates[0]; ; month = shiftMonth(month, 1)) {
      const range = monthRange(month, STATS_TIME_ZONE);
      if (!range) throw new Error(`月份格式不對：${month}`);
      if (range.to > deadline) return closed;
      if (skip.has(month)) continue;
      if (await this.stats.closeMonth({ month, ...range, closedAt: now }))
        closed.push(month);
    }
  }
}
