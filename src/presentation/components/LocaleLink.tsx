"use client";

import Link from "next/link";
import { useCallback, type ComponentProps } from "react";
import { withLocale } from "@/domain/i18n/localePath";
import { useRouteLocale } from "./LocaleProvider";

/**
 * 站內路徑加上網址上的語言（"/exam" → "/en/exam"，#360）；"#…"、"mailto:"、外部網址不動。
 * 用網址的語言、不用翻譯的語言：考試介面固定英文（FixedLocale），連結還是要留在使用者的語言。
 * 沒有 LocaleProvider（元件測試）時原樣回傳，proxy 會補上語言。
 */
export function useLocalePath(): (href: string) => string {
  const locale = useRouteLocale();
  return useCallback(
    (href: string) => (locale ? withLocale(href, locale) : href),
    [locale],
  );
}

/** 站內連結一律用這個（不要直接用 next/link 或 <a href="/…">） */
export function LocaleLink({
  href,
  ...props
}: ComponentProps<typeof Link> & { href: string }) {
  const localize = useLocalePath();
  return <Link href={localize(href)} {...props} />;
}

/**
 * 一般的 <a>（整頁換頁），站內路徑加上語言。網站頂列、側邊欄這類連結用它：
 * 整頁換頁時考試中的離開提醒（beforeunload）才擋得到。
 */
export function LocaleAnchor({ href, ...props }: ComponentProps<"a"> & { href: string }) {
  const localize = useLocalePath();
  return <a href={localize(href)} {...props} />;
}
