"use client";

import { useTranslations } from "next-intl";
import { LocaleAnchor } from "./LocaleLink";

/**
 * 「隱私權政策」連結（#392；首頁頁尾、登入表單、AppShell 頁尾）。手機點擊區 44px 高。
 * newTab：開新分頁，打到一半的 email、正在看的成績頁不會不見。
 */
export function PrivacyLink({ newTab = false }: { newTab?: boolean }) {
  const t = useTranslations("common");
  return (
    <LocaleAnchor
      href="/privacy"
      {...(newTab && { target: "_blank", rel: "noopener" })}
      className="underline underline-offset-2 hover:text-primary-hover max-md:inline-flex max-md:min-h-11 max-md:items-center max-md:px-2"
    >
      {t("privacy")}
    </LocaleAnchor>
  );
}
