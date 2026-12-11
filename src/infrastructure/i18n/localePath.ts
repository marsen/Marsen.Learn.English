import { getLocale } from "next-intl/server";
import { FALLBACK_LOCALE, isLocale, type Locale } from "@/domain/i18n/locale";
import { withLocale } from "@/domain/i18n/localePath";

/** 這個請求的語言（網址上的，proxy 交給 next-intl 的；拿不到就英文） */
export async function currentLocale(): Promise<Locale> {
  const locale = await getLocale();
  return isLocale(locale) ? locale : FALLBACK_LOCALE;
}

/** 伺服器端導向用：站內路徑加上這個請求的語言（"/exam" → "/en/exam"） */
export async function localePath(path: string): Promise<string> {
  return withLocale(path, await currentLocale());
}
