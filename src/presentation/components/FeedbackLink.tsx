"use client";

import { useTranslations } from "next-intl";

/**
 * 考生頁面的「意見回饋」連結（Google 表單，網址由頁面從環境變數傳進來）。
 * 開新分頁：考到一半點了也不會離開考卷。
 */
export function FeedbackLink({ href }: { href: string }) {
  const t = useTranslations("common");
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="underline underline-offset-2 hover:text-primary-hover"
    >
      {t("feedback")}
    </a>
  );
}
