/**
 * 使用者的時區（#363）：「本月」照使用者的時區切，跟畫面上的時間（#358 LocalTime）一致。
 * 瀏覽器把自己的時區（IANA 名稱，例如 Asia/Taipei）寫進這個 cookie，伺服器讀。
 */
export const TIME_ZONE_COOKIE = "tz";

/**
 * 還不知道使用者時區（第一次進站、cookie 被清掉、時區名稱不認得）時先用台灣時間：
 * 使用者主要在台灣，跟改版前的算法一樣；瀏覽器寫好 cookie 後頁面會重新載入成使用者的時區。
 */
export const FALLBACK_TIME_ZONE = "Asia/Taipei";

/** 是不是認得的 IANA 時區名稱 */
export function isTimeZone(v: unknown): v is string {
  if (typeof v !== "string" || v === "") return false;
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: v });
    return true;
  } catch (e) {
    if (e instanceof RangeError) return false;
    throw e;
  }
}

/** 決定這個請求用哪個時區：cookie 認得就用，否則用 FALLBACK_TIME_ZONE */
export function resolveTimeZone(cookie: string | null | undefined): string {
  return isTimeZone(cookie) ? cookie : FALLBACK_TIME_ZONE;
}
