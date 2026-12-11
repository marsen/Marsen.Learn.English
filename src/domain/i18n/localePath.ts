import { isLocale, type Locale } from "./locale";

/**
 * 網址帶語言（#360）：每一頁都是 /<語言>/…（例如 /zh-TW/exam、/en/exam）。
 * 這裡是「路徑 ↔ 語言」的轉換規則，伺服器端導向、瀏覽器端連結、proxy 都用這幾個函式。
 */

/** 路徑的第一段是哪種語言；不是語言回傳 null（"/en/exam" → "en"、"/exam" → null） */
export function localeOfPath(pathname: string): Locale | null {
  const first = pathname.split(/[?#]/)[0].split("/")[1];
  return isLocale(first) ? first : null;
}

/** 拿掉路徑開頭的語言（"/en/exam" → "/exam"、"/en" → "/"）；沒有語言就原樣回傳 */
export function stripLocale(pathname: string): string {
  const locale = localeOfPath(pathname);
  if (!locale) return pathname;
  const rest = pathname.slice(locale.length + 1);
  return rest === "" || rest === "/" ? "/" : rest;
}

/**
 * 站內路徑加上語言：已經有語言就換掉（不會疊兩層），查詢字串、# 保留。
 * 只處理以單一 "/" 開頭的站內路徑；"#…"、"mailto:"、外部網址、"//…" 原樣回傳。
 */
export function withLocale(href: string, locale: Locale): string {
  if (!href.startsWith("/") || href[1] === "/" || href[1] === "\\") return href;
  const cut = href.search(/[?#]/);
  const pathname = cut < 0 ? href : href.slice(0, cut);
  const rest = cut < 0 ? "" : href.slice(cut);
  const base = stripLocale(pathname);
  return `/${locale}${base === "/" ? "" : base}${rest}`;
}
