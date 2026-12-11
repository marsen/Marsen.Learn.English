"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { TIME_ZONE_COOKIE } from "@/domain/i18n/timeZone";

const ONE_YEAR = 60 * 60 * 24 * 365;

/** document.cookie 裡的時區；沒有回傳 null。IANA 名稱只有英數、/、_、+、-，cookie 不用編碼 */
export function readTimeZoneCookie(cookie: string): string | null {
  for (const part of cookie.split(";")) {
    const [name, ...rest] = part.trim().split("=");
    if (name === TIME_ZONE_COOKIE) return rest.join("=");
  }
  return null;
}

/**
 * 把瀏覽器的時區寫進 cookie，讓伺服器照使用者的時區切「本月」（#363）。
 * 放在用到「本月」的頁面：cookie 跟瀏覽器時區不一樣（第一次來、換了時區）就寫入並重新取一次頁面資料，
 * 一樣就什麼都不做。重新取資料不會丟掉瀏覽器端的狀態（router.refresh）。
 */
export function TimeZoneCookie() {
  const router = useRouter();
  useEffect(() => {
    const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (!timeZone || readTimeZoneCookie(document.cookie) === timeZone) return;
    document.cookie = `${TIME_ZONE_COOKIE}=${timeZone}; path=/; max-age=${ONE_YEAR}; samesite=lax`;
    router.refresh();
  }, [router]);
  return null;
}
