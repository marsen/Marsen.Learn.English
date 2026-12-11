/**
 * 日期時間的顯示格式，全站共用（#358）。
 * - 只有短格式：`MM/DD HH:mm`（24 小時制）或只有日期的 `MM/DD`；中英文介面一樣
 * - 時區由呼叫端傳入：畫面上一律用瀏覽器的時區（ui/LocalTime），伺服器不猜
 * - 資料庫存 UTC，傳進來的是時間點（Date 或 ISO 字串）
 */
export type TimeInput = Date | string;

export type TimeFormat = "dateTime" | "day";

const DATE_TIME: Intl.DateTimeFormatOptions = {
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
};
const DAY: Intl.DateTimeFormatOptions = { month: "2-digit", day: "2-digit" };

/** 拆成月、日、時、分自己組，不靠語系的格式（各版 ICU 的空白、順序不一樣） */
const parts = (
  input: TimeInput,
  timeZone: string,
  options: Intl.DateTimeFormatOptions,
) => {
  const fmt = new Intl.DateTimeFormat("en-US", { ...options, timeZone });
  const got: Partial<Record<Intl.DateTimeFormatPartTypes, string>> = {};
  for (const p of fmt.formatToParts(new Date(input))) got[p.type] = p.value;
  return got;
};

/** 10/23 14:05 */
export const formatDateTime = (input: TimeInput, timeZone: string) => {
  const p = parts(input, timeZone, DATE_TIME);
  return `${p.month}/${p.day} ${p.hour}:${p.minute}`;
};

/** 10/23 */
export const formatDay = (input: TimeInput, timeZone: string) => {
  const p = parts(input, timeZone, DAY);
  return `${p.month}/${p.day}`;
};

export const formatTime = (input: TimeInput, timeZone: string, format: TimeFormat) =>
  format === "day" ? formatDay(input, timeZone) : formatDateTime(input, timeZone);
