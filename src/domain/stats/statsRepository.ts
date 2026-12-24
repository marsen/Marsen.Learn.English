import type { MonthlySetStats, MonthlyTotals } from "./monthlyStats";

/** 要月結的月份，範圍 [from, to) */
export type MonthToClose = { month: string; from: Date; to: Date; closedAt: Date };

/** 每月統計與明細清理的儲存 port（#402）。 */
export interface StatsRepository {
  /** 最早一筆明細（作答開考、登入碼建立）的時間；都沒有回 null */
  earliestRecordAt(): Promise<Date | null>;

  /** 已月結的月份，舊的在前 */
  closedMonths(): Promise<string[]>;

  /** 月結一個月：兩張統計表一起寫，要嘛都寫、要嘛都沒寫。已月結的不動，回 false */
  closeMonth(input: MonthToClose): Promise<boolean>;

  /** 刪掉 before 之前建立、那個月已月結的登入碼紀錄；回刪了幾筆 */
  deleteLoginTokens(before: Date): Promise<number>;

  /** 刪掉 before 之前開考、沒有帳號、那個月已月結的路人作答；回刪了幾筆 */
  deleteGuestAttempts(before: Date): Promise<number>;

  /** 已月結的每月數字，新的在前 */
  listMonthly(): Promise<MonthlyTotals[]>;

  /** 已月結的每份考卷數字，新的在前 */
  listMonthlySets(): Promise<MonthlySetStats[]>;
}
