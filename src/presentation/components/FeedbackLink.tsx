"use client";

import { useTranslations } from "next-intl";

/**
 * 「意見回饋」連結（Google 表單，網址由 AppShell、首頁從環境變數傳進來；每個角色的頁面都有）。
 * 開新分頁：考到一半點了也不會離開考卷。
 * 手機加上下內距，點擊區 44px 高（文字位置不變的話外面的容器要少給一點留白）。
 */
export function FeedbackLink({ href }: { href: string }) {
  const t = useTranslations("common");
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="underline underline-offset-2 hover:text-primary-hover max-md:inline-block max-md:px-2 max-md:py-3"
    >
      {t("feedback")}
    </a>
  );
}
