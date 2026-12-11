import { cookies } from "next/headers";
import { resolveTimeZone, TIME_ZONE_COOKIE } from "@/domain/i18n/timeZone";

/**
 * 這個請求的使用者時區（#363）：瀏覽器寫的 cookie（presentation/components/TimeZoneCookie），
 * 沒有或不認得就用 FALLBACK_TIME_ZONE。
 */
export async function userTimeZone(): Promise<string> {
  return resolveTimeZone((await cookies()).get(TIME_ZONE_COOKIE)?.value);
}
