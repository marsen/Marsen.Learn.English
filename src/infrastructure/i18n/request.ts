import { cookies, headers } from "next/headers";
import { getRequestConfig } from "next-intl/server";
import { isLocale, LOCALE_COOKIE, resolveLocale } from "@/domain/i18n/locale";
import { loadMessages } from "./messages";

export const TIME_ZONE = "Asia/Taipei";

/**
 * next-intl 的請求設定：語言看網址（/zh-TW/…、/en/…，src/proxy.ts 交給 next-intl 的）。
 * 網址沒有語言的請求（例如找不到的檔案）才看 cookie（手動切換過）→ 瀏覽器語言。
 * 之後切換在瀏覽器完成（presentation/components/LocaleProvider）。
 */
export default getRequestConfig(async ({ requestLocale }) => {
  const requested = await requestLocale;
  const locale = isLocale(requested)
    ? requested
    : resolveLocale({
        cookie: (await cookies()).get(LOCALE_COOKIE)?.value,
        acceptLanguage: (await headers()).get("accept-language"),
      });
  return { locale, messages: await loadMessages(locale), timeZone: TIME_ZONE };
});
