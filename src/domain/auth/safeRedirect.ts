import { stripLocale } from "@/domain/i18n/localePath";

/** 登入後要回去的路徑最長多少字（再長就當成不合格） */
const MAX_LENGTH = 2048;

/** 最多解幾層網址編碼來檢查（%252F → %2F → /） */
const MAX_DECODE_DEPTH = 3;

// 控制字元（含 tab、換行）：瀏覽器解析網址時會直接拿掉，可能把 "/\t/evil" 變成 "//evil"
const CONTROL_CHARS = /[\u0000-\u001f\u007f]/;

/** 單一層：以單一 "/" 開頭、第二個字不是 "/" 或 "\"、沒有反斜線、沒有控制字元 */
function isSafeLayer(path: string): boolean {
  if (!path.startsWith("/")) return false;
  if (path[1] === "/" || path[1] === "\\") return false;
  if (path.includes("\\")) return false;
  if (CONTROL_CHARS.test(path)) return false;
  return true;
}

/**
 * 登入後要回去的站內路徑（防 open redirect）。
 * 只收以單一 "/" 開頭的站內路徑；"//"、"/\"、任何 scheme、編碼繞道（%2F%2F、%5C…）、
 * 控制字元、登入頁自己（含 /en/login 這種帶語言的）都不收。
 * 回傳的路徑可能帶語言、也可能不帶；導向前由呼叫端換成目前的語言（withLocale）。
 * 不合格回傳 null，由呼叫端退回預設去處。
 */
export function safeRedirectPath(input: unknown): string | null {
  if (typeof input !== "string") return null;
  if (input.length === 0 || input.length > MAX_LENGTH) return null;

  let layer = input;
  for (let depth = 0; depth <= MAX_DECODE_DEPTH; depth++) {
    if (!isSafeLayer(layer)) return null;
    let decoded: string;
    try {
      decoded = decodeURIComponent(layer);
    } catch {
      return null;
    }
    if (decoded === layer) break;
    if (depth === MAX_DECODE_DEPTH) return null; // 編碼層數太多，當成繞道
    layer = decoded;
  }

  // 回登入頁會繞圈，直接走預設去處（網址帶語言也一樣，#360）
  const pathname = stripLocale(input.split(/[?#]/)[0]);
  if (pathname === "/login" || pathname.startsWith("/login/")) return null;
  return input;
}
