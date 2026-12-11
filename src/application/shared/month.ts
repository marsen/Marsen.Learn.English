/**
 * 依使用者時區切月份（#363）。timeZone 是 IANA 名稱（例如 Asia/Taipei），有日光節約的時區也算得對。
 * 月份字串格式 YYYY-MM，例如 2026-10。
 */
const MONTH = /^(\d{4})-(0[1-9]|1[0-2])$/;

const formatters = new Map<string, Intl.DateTimeFormat>();

function formatter(timeZone: string): Intl.DateTimeFormat {
  let f = formatters.get(timeZone);
  if (!f) {
    f = new Intl.DateTimeFormat("en-US", {
      timeZone,
      hourCycle: "h23",
      year: "numeric",
      month: "numeric",
      day: "numeric",
      hour: "numeric",
      minute: "numeric",
      second: "numeric",
    });
    formatters.set(timeZone, f);
  }
  return f;
}

type WallClock = Record<"year" | "month" | "day" | "hour" | "minute" | "second", number>;

/** 某個時間點在這個時區的年月日時分秒（月份從 1 開始） */
function wallClock(at: Date, timeZone: string): WallClock {
  const parts: Record<string, number> = {};
  for (const p of formatter(timeZone).formatToParts(at))
    if (p.type !== "literal") parts[p.type] = Number(p.value);
  return parts as WallClock;
}

/** 這個時間點，時區比 UTC 快多少毫秒（台灣 = +8 小時） */
function offsetMs(at: number, timeZone: string): number {
  const w = wallClock(new Date(at), timeZone);
  const wallAsUtc = Date.UTC(w.year, w.month - 1, w.day, w.hour, w.minute, w.second);
  return wallAsUtc - Math.floor(at / 1000) * 1000;
}

/** 這個時區 y 年 m 月（0 起算，可超出 0–11）1 號 00:00 的時間點 */
function monthStart(y: number, m: number, timeZone: string): Date {
  const wall = Date.UTC(y, m, 1);
  // 先用 wall 當下的時差猜，再用猜到的時間點的時差修正一次（跨日光節約時兩者不同）
  const guess = wall - offsetMs(wall, timeZone);
  return new Date(wall - offsetMs(guess, timeZone));
}

/** now 在這個時區是哪個月 */
export function monthOf(now: Date, timeZone: string): string {
  const w = wallClock(now, timeZone);
  return `${w.year}-${String(w.month).padStart(2, "0")}`;
}

/** 這個時區這個月 1 號 00:00 */
export function startOfMonth(now: Date, timeZone: string): Date {
  const w = wallClock(now, timeZone);
  return monthStart(w.year, w.month - 1, timeZone);
}

/** 前後移幾個月 */
export function shiftMonth(month: string, by: number): string {
  const [y, m] = month.split("-").map(Number);
  const d = new Date(Date.UTC(y, m - 1 + by, 1));
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

/** 月份在這個時區的範圍 [from, to)；格式不對回傳 null */
export function monthRange(
  month: string,
  timeZone: string,
): { from: Date; to: Date } | null {
  const hit = MONTH.exec(month);
  if (!hit) return null;
  const y = Number(hit[1]);
  const m = Number(hit[2]) - 1;
  return { from: monthStart(y, m, timeZone), to: monthStart(y, m + 1, timeZone) };
}
