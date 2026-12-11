"use client";

import { useTranslations } from "next-intl";
import { RichMsg } from "@/presentation/components/RichMsg";
import { InfoTip } from "@/presentation/components/ui/InfoTip";

/** /exam 路人看到的提示：「註冊考更多 ⓘ」，ⓘ 裡說明免費考卷和註冊的好處（#359） */
export function GuestHint() {
  const t = useTranslations();
  return (
    <p className="mt-6 text-sm text-muted-foreground">
      <RichMsg id="examList.guestHint" />
      <InfoTip label={t("common.moreInfo")} className="ml-1 align-middle">
        {t("examList.guestHintInfo")}
      </InfoTip>
    </p>
  );
}
