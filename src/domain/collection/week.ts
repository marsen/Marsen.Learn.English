/**
 * 每週送的「一週」（#370）：台灣時間星期一 00:00 起的 7 天，全站一致。
 * 使用者主要在台灣；全站同一個切點，「這週拿過沒」只看一個鍵，不會因為換時區多拿或少拿。
 * 台灣沒有日光節約，固定 UTC+8，用算術就算得出來。
 */
const DAY_MS = 24 * 60 * 60 * 1000;
const WEEK_MS = 7 * DAY_MS;
const TAIPEI_OFFSET_MS = 8 * 60 * 60 * 1000;
/** 1970-01-05 是星期一；它的台灣 00:00＝UTC 1970-01-04 16:00 */
const FIRST_MONDAY_MS = Date.UTC(1970, 0, 5) - TAIPEI_OFFSET_MS;

/** at 所在這週的開始：台灣時間星期一 00:00 */
export function weekStartOf(at: Date): Date {
  const weeks = Math.floor((at.getTime() - FIRST_MONDAY_MS) / WEEK_MS);
  return new Date(FIRST_MONDAY_MS + weeks * WEEK_MS);
}

/** 下一週的開始（下一份每週送的考卷最早什麼時候到） */
export function nextWeekStartOf(at: Date): Date {
  return new Date(weekStartOf(at).getTime() + WEEK_MS);
}

/** 這週的鍵：這週星期一的台灣日期 YYYY-MM-DD */
export function weekKeyOf(at: Date): string {
  return new Date(weekStartOf(at).getTime() + TAIPEI_OFFSET_MS)
    .toISOString()
    .slice(0, 10);
}
