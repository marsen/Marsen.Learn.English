import type { Account } from "@/domain/account/account";
import { can } from "@/domain/account/permission";
import type { MonthlySetStats, MonthlyTotals } from "@/domain/stats/monthlyStats";
import type { StatsRepository } from "@/domain/stats/statsRepository";

export type MonthRow = MonthlyTotals & {
  started: number;
  submitted: number;
  /** 平均得分率 0～1；沒有人交卷是 null */
  averageRate: number | null;
  perfect: number;
};

export type SetRow = {
  month: string;
  setId: string;
  title: string | null;
  started: number;
  submitted: number;
  averageRate: number | null;
  perfect: number;
};

export type MonthlyStatsView = {
  /** 已月結的月份，新的在前 */
  months: MonthRow[];
  /** 每月、每份考卷，新的在前 */
  sets: SetRow[];
};

const rate = (score: number, total: number) => (total > 0 ? score / total : null);

const sum = (
  rows: MonthlySetStats[],
  key: "guestStarted" | "guestSubmitted" | "scoreSum" | "totalSum" | "perfect",
) => rows.reduce((n, r) => n + r[key], 0);

/** 統計頁（管理員，#402）：只讀已月結的數字，不即時計算。 */
export class GetMonthlyStats {
  constructor(private readonly stats: StatsRepository) {}

  async execute(input: { actor: Account }): Promise<MonthlyStatsView | null> {
    if (!can(input.actor.roles, "setExamAccess")) return null;
    const [totals, sets] = await Promise.all([
      this.stats.listMonthly(),
      this.stats.listMonthlySets(),
    ]);
    return {
      months: totals.map((m) => {
        const own = sets.filter((s) => s.month === m.month);
        return {
          ...m,
          started: sum(own, "guestStarted"),
          submitted: sum(own, "guestSubmitted"),
          averageRate: rate(sum(own, "scoreSum"), sum(own, "totalSum")),
          perfect: sum(own, "perfect"),
        };
      }),
      sets: sets.map((s) => ({
        month: s.month,
        setId: s.setId,
        title: s.title,
        started: s.guestStarted,
        submitted: s.guestSubmitted,
        averageRate: rate(s.scoreSum, s.totalSum),
        perfect: s.perfect,
      })),
    };
  }
}
