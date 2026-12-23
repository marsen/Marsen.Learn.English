import type { Metadata, MetadataRoute } from "next";
import { FALLBACK_LOCALE, isLocale, LOCALES, type Locale } from "@/domain/i18n/locale";
import { withLocale } from "@/domain/i18n/localePath";

/**
 * 搜尋引擎用的中繼資料（#360）。這裡只組資料，翻譯文字由各頁的 generateMetadata 取好傳進來
 * （getTranslations 只能在 generateMetadata 用，見 presentation/lib/i18nRules.test.ts）。
 */

/** 可以被收錄的頁面（不含語言）。其他頁面都要寫 noindex，seo.test.ts 會掃 */
export const INDEXABLE_PAGES = ["/", "/exam", "/exam/[setId]", "/privacy"] as const;

/** generateMetadata 拿到的網址語言（不認得的由 [locale]/layout 回 404，這裡只是給型別） */
export function asLocale(value: string): Locale {
  return isLocale(value) ? value : FALLBACK_LOCALE;
}

/** 完整網址：SITE_URL＋路徑 */
export function absoluteUrl(siteUrl: string, path: string): string {
  return new URL(path, siteUrl).toString();
}

/**
 * 同一頁各語言的網址（hreflang）＋x-default。
 * x-default 是不帶語言的網址：proxy 依 cookie、瀏覽器語言導到適合的語言。
 */
export function languageAlternates(
  siteUrl: string,
  path: string,
): Record<string, string> {
  return {
    ...Object.fromEntries(
      LOCALES.map((l) => [l, absoluteUrl(siteUrl, withLocale(path, l))]),
    ),
    "x-default": absoluteUrl(siteUrl, path),
  };
}

/** Open Graph 的語言寫法（zh-TW → zh_TW） */
const ogLocale = (l: Locale) => l.replace("-", "_");

/**
 * 可收錄頁面的中繼資料：canonical（這個語言自己的網址）、hreflang、Open Graph、Twitter card、index。
 * path 不含語言（例如 "/exam"）。
 */
export function seoMetadata(input: {
  siteUrl: string;
  locale: Locale;
  path: string;
  title: string;
  description: string;
  siteName: string;
}): Metadata {
  const { siteUrl, locale, path, title, description, siteName } = input;
  const url = absoluteUrl(siteUrl, withLocale(path, locale));
  return {
    title,
    description,
    robots: { index: true, follow: true },
    alternates: { canonical: url, languages: languageAlternates(siteUrl, path) },
    openGraph: {
      type: "website",
      url,
      siteName,
      title,
      description,
      locale: ogLocale(locale),
      alternateLocale: LOCALES.filter((l) => l !== locale).map(ogLocale),
    },
    twitter: { card: "summary", title, description },
  };
}

/** sitemap：每個路徑每種語言一筆，各自帶上所有語言的網址 */
export function sitemapEntries(
  siteUrl: string,
  paths: readonly string[],
): MetadataRoute.Sitemap {
  return paths.flatMap((path) =>
    LOCALES.map((l) => ({
      url: absoluteUrl(siteUrl, withLocale(path, l)),
      alternates: { languages: languageAlternates(siteUrl, path) },
    })),
  );
}

/**
 * robots.txt：全部允許；後台（帶語言的頁面、不帶語言的 route handler）和錄音不用爬。
 * 成績、登入頁不擋，讓搜尋引擎看得到頁面上的 noindex。
 */
export function robotsRules(siteUrl: string): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      disallow: ["/*/admin", "/admin/", "/exam/*/audio"],
    },
    sitemap: absoluteUrl(siteUrl, "/sitemap.xml"),
  };
}
