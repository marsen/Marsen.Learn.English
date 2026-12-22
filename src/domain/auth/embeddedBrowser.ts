/** LINE、Facebook（含 Messenger）、Instagram 的 App 內建瀏覽器會在 User-Agent 寫的字 */
const EMBEDDED = /\bLine\/|FBAN|FBAV|FB_IAB|Instagram/;

/**
 * 是不是 App 裡面內建的瀏覽器。Google 不准在那裡登入（disallowed_useragent），所以不顯示 Google 按鈕。
 * 只拿來決定顯示；不知道是什麼瀏覽器（沒有 User-Agent）當一般瀏覽器。
 */
export function isEmbeddedBrowser(userAgent: string | null): boolean {
  return userAgent !== null && EMBEDDED.test(userAgent);
}
