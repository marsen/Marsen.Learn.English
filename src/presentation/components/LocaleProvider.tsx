"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { NextIntlClientProvider, type AbstractIntlMessages } from "next-intl";
import { isLocale, LOCALE_COOKIE, type Locale } from "@/domain/i18n/locale";
import { localeOfPath, withLocale } from "@/domain/i18n/localePath";

const ONE_YEAR = 60 * 60 * 24 * 365;

const SetLocaleContext = createContext<(locale: string) => void>(() => {});

/** 網址上的語言（站內連結用；FixedLocale 不會改它）。沒有 LocaleProvider 時是 null */
const RouteLocaleContext = createContext<Locale | null>(null);

/** 所有語言的翻譯檔與時區：給 FixedLocale 取固定語言那份 */
const AllMessagesContext = createContext<{
  messages: Record<Locale, AbstractIntlMessages>;
  timeZone: string;
} | null>(null);

/** 切換介面語言（在瀏覽器直接換，不用重新整理） */
export const useSetLocale = () => useContext(SetLocaleContext);

/** 網址上的語言：站內連結要帶這個語言（LocaleLink、useLocalePath） */
export const useRouteLocale = () => useContext(RouteLocaleContext);

/**
 * 介面語言看網址（/zh-TW/…、/en/…，#360）：伺服器產生的頁面和瀏覽器一致，不會閃。
 * 切換時只在瀏覽器把網址換成另一種語言（history.replaceState，Next 的 usePathname 會跟著變）、寫 cookie，
 * 不回伺服器重新產生頁面，考到一半切換也不會丟掉作答。
 * 所以有翻譯文字的元件都要是瀏覽器端元件（"use client"），見 CLAUDE.md「多語系」。
 * 網址沒有語言的頁面（找不到的檔案）用 initialLocale，切換只換畫面、寫 cookie。
 */
export function LocaleProvider({
  initialLocale,
  messages,
  timeZone,
  children,
}: {
  initialLocale: Locale;
  /** 所有語言的翻譯檔，切換時不用再下載 */
  messages: Record<Locale, AbstractIntlMessages>;
  timeZone: string;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const fromUrl = pathname ? localeOfPath(pathname) : null;
  const [fallback, setFallback] = useState<Locale>(initialLocale);
  const locale = fromUrl ?? fallback;

  useEffect(() => {
    document.documentElement.lang = locale === "zh-TW" ? "zh-Hant" : locale;
  }, [locale]);

  const change = (next: string) => {
    if (!isLocale(next)) return;
    document.cookie = `${LOCALE_COOKIE}=${next}; path=/; max-age=${ONE_YEAR}; samesite=lax`;
    if (!fromUrl) return setFallback(next);
    const { pathname: path, search, hash } = window.location;
    window.history.replaceState(null, "", withLocale(`${path}${search}${hash}`, next));
  };

  return (
    <SetLocaleContext.Provider value={change}>
      <RouteLocaleContext.Provider value={locale}>
        <AllMessagesContext.Provider value={{ messages, timeZone }}>
          <NextIntlClientProvider
            locale={locale}
            messages={messages[locale]}
            timeZone={timeZone}
          >
            {children}
          </NextIntlClientProvider>
        </AllMessagesContext.Provider>
      </RouteLocaleContext.Provider>
    </SetLocaleContext.Provider>
  );
}

/**
 * 包在裡面的元件固定用某個語言，不跟語言切換走（例如考試介面固定英文，#341）。
 * 翻譯檔一開始就全部送到瀏覽器了（LocaleProvider），這裡只是改取那一份；外面的頁面照常切換。
 * lang 標在外層 div，螢幕閱讀器才會用那個語言念；display: contents 不多一層排版（黏頂列、底部列照舊）
 */
export function FixedLocale({
  locale,
  children,
}: {
  locale: Locale;
  children: ReactNode;
}) {
  const all = useContext(AllMessagesContext);
  if (!all) throw new Error("FixedLocale 要放在 LocaleProvider 裡面");
  return (
    <div lang={locale === "zh-TW" ? "zh-Hant" : locale} className="contents">
      <NextIntlClientProvider
        locale={locale}
        messages={all.messages[locale]}
        timeZone={all.timeZone}
      >
        {children}
      </NextIntlClientProvider>
    </div>
  );
}
