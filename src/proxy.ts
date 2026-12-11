import { NextResponse, type NextRequest } from "next/server";
import createMiddleware from "next-intl/middleware";
import { FALLBACK_LOCALE, LOCALE_COOKIE, LOCALES } from "@/domain/i18n/locale";
import { routeForLocale } from "@/app/lib/localeProxy";

/**
 * 網址帶語言（#360）。規則在 app/lib/localeProxy.ts：
 * - 沒帶語言 → 307 導到帶語言的網址（每個人導去的語言不同，所以不用永久導向）
 * - 帶語言 → next-intl 把這個請求的語言交給伺服器端（頁面、Server Action 的 getLocale）。
 *   語言偵測、cookie、Link header 都關掉：偵測由上面自己做（簡體也導繁中），cookie 只在手動切換時寫
 * 權限不在這裡檢查，每一頁自己守門（見 admin 的 adminGuards.test.ts）。
 */
const markLocale = createMiddleware({
  locales: LOCALES,
  defaultLocale: FALLBACK_LOCALE,
  localePrefix: "always",
  localeDetection: false,
  localeCookie: false,
  alternateLinks: false,
});

export default function proxy(request: NextRequest) {
  const route = routeForLocale({
    pathname: request.nextUrl.pathname,
    cookie: request.cookies.get(LOCALE_COOKIE)?.value,
    acceptLanguage: request.headers.get("accept-language"),
  });
  if (route.kind === "skip") return NextResponse.next();
  if (route.kind === "localized") return markLocale(request);
  const url = request.nextUrl.clone();
  url.pathname = route.pathname;
  const response = NextResponse.redirect(url);
  response.headers.set("Vary", "Cookie, Accept-Language");
  return response;
}

export const config = {
  // 不碰 Next 內部檔案、有副檔名的檔案（robots.txt、sitemap.xml、public/ 的錄音…）
  matcher: "/((?!_next|_vercel|.*\\..*).*)",
};
