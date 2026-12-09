"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { NextIntlClientProvider, type AbstractIntlMessages } from "next-intl";
import { isLocale, LOCALE_COOKIE, type Locale } from "@/domain/i18n/locale";

const ONE_YEAR = 60 * 60 * 24 * 365;

const SetLocaleContext = createContext<(locale: string) => void>(() => {});

/** 所有語言的翻譯檔與時區：給 FixedLocale 取固定語言那份 */
const AllMessagesContext = createContext<{
  messages: Record<Locale, AbstractIntlMessages>;
  timeZone: string;
} | null>(null);

/** 切換介面語言（在瀏覽器直接換，不用重新整理） */
export const useSetLocale = () => useContext(SetLocaleContext);

/**
 * 介面語言放在瀏覽器：第一次的語言由伺服器決定（cookie → 瀏覽器語言），所以不會閃；
 * 之後切換只在瀏覽器換翻譯、寫 cookie，不回伺服器重新產生頁面。
 * 所以有翻譯文字的元件都要是瀏覽器端元件（"use client"），見 CLAUDE.md「多語系」。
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
  const [locale, setLocale] = useState<Locale>(initialLocale);

  useEffect(() => {
    document.documentElement.lang = locale === "zh-TW" ? "zh-Hant" : locale;
  }, [locale]);

  const change = (next: string) => {
    if (!isLocale(next)) return;
    document.cookie = `${LOCALE_COOKIE}=${next}; path=/; max-age=${ONE_YEAR}; samesite=lax`;
    setLocale(next);
  };

  return (
    <SetLocaleContext.Provider value={change}>
      <AllMessagesContext.Provider value={{ messages, timeZone }}>
        <NextIntlClientProvider
          locale={locale}
          messages={messages[locale]}
          timeZone={timeZone}
        >
          {children}
        </NextIntlClientProvider>
      </AllMessagesContext.Provider>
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
