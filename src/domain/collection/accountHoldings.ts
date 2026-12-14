import type { HoldingSource } from "./holding";

/** 某帳號有效擁有（整份、還沒放掉）的一份考卷，管理員看帳號用（#376） */
export type HeldExam = {
  accountId: string;
  setId: string;
  /** 題組標題；題組資料不在了是 null（已刪除的題組還在，標題照樣有） */
  title: string | null;
  source: HoldingSource;
  acquiredAt: Date;
};

/** 一個帳號擁有的考卷：幾份、各來源幾份、哪幾份 */
export type AccountHoldings = {
  total: number;
  bySource: Partial<Record<HoldingSource, number>>;
  /** 照拿到的時間排，早的在前 */
  exams: Omit<HeldExam, "accountId">[];
};

export const NO_HOLDINGS: AccountHoldings = { total: 0, bySource: {}, exams: [] };

/** 把所有帳號的有效擁有依帳號分好、算份數（沒擁有的帳號不在裡面，用 NO_HOLDINGS） */
export function holdingsByAccount(
  rows: readonly HeldExam[],
): Map<string, AccountHoldings> {
  const out = new Map<string, AccountHoldings>();
  const sorted = [...rows].sort(
    (a, b) =>
      a.acquiredAt.getTime() - b.acquiredAt.getTime() ||
      (a.setId < b.setId ? -1 : a.setId > b.setId ? 1 : 0),
  );
  for (const { accountId, ...exam } of sorted) {
    const h = out.get(accountId) ?? { total: 0, bySource: {}, exams: [] };
    h.total += 1;
    h.bySource[exam.source] = (h.bySource[exam.source] ?? 0) + 1;
    h.exams.push(exam);
    out.set(accountId, h);
  }
  return out;
}
