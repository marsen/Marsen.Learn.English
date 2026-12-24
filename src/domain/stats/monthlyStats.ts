/**
 * 每月統計與明細清理（#402）的規則。設計：docs/402-…/designs/design-stats-cleanup.md。
 * 明細（路人作答、登入碼紀錄）到期會刪，刪之前先把那個月的數字存起來（月結）。
 */

/** 月份一律照台灣時區切，不看使用者或部署機器的時區 */
export const STATS_TIME_ZONE = "Asia/Taipei";

const DAY_MS = 24 * 60 * 60 * 1000;

/** 月底過後滿幾天才月結 */
export const CLOSE_AFTER_DAYS = 7;

/** 登入碼紀錄保存幾天（#342 決定 2） */
export const LOGIN_TOKEN_KEEP_DAYS = 180;

/** 沒有帳號的路人作答保存幾年（#342 決定 3） */
export const GUEST_ATTEMPT_KEEP_YEARS = 2;

/** 在這之前（不含）就結束的月份才能月結 */
export function closableBefore(now: Date): Date {
  return new Date(now.getTime() - CLOSE_AFTER_DAYS * DAY_MS);
}

/** 在這之前（不含）建立的登入碼紀錄到期 */
export function loginTokenCutoff(now: Date): Date {
  return new Date(now.getTime() - LOGIN_TOKEN_KEEP_DAYS * DAY_MS);
}

/** 在這之前（不含）開考的路人作答到期：往前推日曆年，2 月 29 日算 2 月 28 日 */
export function guestAttemptCutoff(now: Date): Date {
  const d = new Date(now);
  d.setUTCFullYear(d.getUTCFullYear() - GUEST_ATTEMPT_KEEP_YEARS);
  if (d.getUTCMonth() !== now.getUTCMonth()) d.setUTCDate(0);
  return d;
}

/** 一個月的全站數字 */
export type MonthlyTotals = {
  /** YYYY-MM */
  month: string;
  guestBrowsers: number;
  loginSent: number;
  loginUsed: number;
};

/** 一個月、一份考卷的路人數字；分數只算交卷的 */
export type MonthlySetStats = {
  month: string;
  setId: string;
  /** 考卷名稱（標記刪除的也有）；查不到是 null */
  title: string | null;
  guestStarted: number;
  guestSubmitted: number;
  scoreSum: number;
  totalSum: number;
  perfect: number;
};
