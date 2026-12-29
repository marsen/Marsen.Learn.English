import { resolveLocale } from "@/domain/i18n/locale";
import { localeOfPath } from "@/domain/i18n/localePath";

/**
 * 不帶語言的 route handler（#360）：錄音、工作室的錄音片段、Google 登入導回來的網址（#386）、邀請連結（#354）。網址不變，proxy 不碰。
 * 新增 route.ts 時加在這裡；localeProxy.test.ts 會掃 src/app 每個 route.ts 檢查。
 */
export const UNLOCALIZED_PATHS: readonly RegExp[] = [
  /^\/exam\/[^/]+\/audio$/,
  /^\/exam\/result\/[^/]+\/audio$/,
  /^\/admin\/sets\/[^/]+\/audio$/,
  /^\/admin\/sets\/[^/]+\/edit\/audio$/,
  /^\/admin\/sets\/[^/]+\/edit\/takes\/[^/]+\/[^/]+$/,
  /^\/admin\/sets\/[^/]+\/edit\/auditions\/[^/]+$/,
  /^\/auth\/google\/callback$/,
  /^\/invite\/[^/]+$/,
];

/**
 * proxy 怎麼處理這個請求：
 * - skip：route handler，不碰
 * - localized：網址已經帶語言，交給 next-intl 標記這個請求的語言
 * - redirect：沒帶語言（舊網址、首頁入口）→ cookie（手動選過）→ 瀏覽器語言 → 英文，導到帶語言的網址
 */
export type LocaleRoute =
  { kind: "skip" } | { kind: "localized" } | { kind: "redirect"; pathname: string };

export function routeForLocale(input: {
  pathname: string;
  cookie: string | null | undefined;
  acceptLanguage: string | null | undefined;
}): LocaleRoute {
  const { pathname } = input;
  if (UNLOCALIZED_PATHS.some((p) => p.test(pathname))) return { kind: "skip" };
  if (localeOfPath(pathname)) return { kind: "localized" };
  // 一律在前面加語言（不用 withLocale：它不碰 "//…" 這種路徑，會導回自己、繞不出來）。
  // 導向的網址由 proxy 用這個請求的網址改 pathname，主機不變，不會變成站外導向
  const locale = resolveLocale(input);
  return { kind: "redirect", pathname: `/${locale}${pathname === "/" ? "" : pathname}` };
}
