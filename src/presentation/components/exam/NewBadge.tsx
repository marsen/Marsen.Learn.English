"use client";

import { useTranslations } from "next-intl";

/** 考卷卡片上的「新」（#370）：發放規則送的、還沒開考過的考卷 */
export function NewBadge() {
  const t = useTranslations("newExams");
  return (
    <span className="shrink-0 rounded bg-primary px-2 py-0.5 text-xs font-medium text-primary-foreground">
      {t("badge")}
    </span>
  );
}
