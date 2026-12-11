import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { LocaleProvider } from "@/presentation/components/LocaleProvider";
import { loadAllMessages } from "@/infrastructure/i18n/messages";
import { TIME_ZONE } from "@/infrastructure/i18n/request";
import { currentLocale } from "@/infrastructure/i18n/localePath";
import { env } from "@/infrastructure/config/env";
import "./globals.css";

/**
 * 全站預設：網址的基準（canonical、hreflang、Open Graph 的完整網址）、預設標題。
 * 不在這裡設 robots：可收錄的頁面自己開 index，其他頁面各自寫 noindex（#360，app/lib/seo.test.ts 會掃）。
 */
export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("common");
  return { metadataBase: new URL(env.siteUrl), title: t("brand") };
}

export default async function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  // 網址上的語言（/zh-TW/…、/en/…）；網址沒有語言時（找不到的檔案）看 cookie → 瀏覽器語言
  const locale = await currentLocale();
  return (
    <html lang={locale === "zh-TW" ? "zh-Hant" : locale}>
      <body className="flex min-h-screen flex-col">
        <LocaleProvider
          initialLocale={locale}
          messages={await loadAllMessages()}
          timeZone={TIME_ZONE}
        >
          {children}
        </LocaleProvider>
      </body>
    </html>
  );
}
