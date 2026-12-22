"use client";

import { useTranslations } from "next-intl";
import type { HoldingSource } from "@/domain/collection/holding";

/**
 * 這份考卷是怎麼來的（#385）：考卷清單、鈴鐺面板、總覽推薦卡共用，放在標題下面自己一行。
 * null（沒擁有、不是學生、來源不認得）什麼都不畫。
 */
export function HoldingSourceLabel({ source }: { source: HoldingSource | null }) {
  const t = useTranslations("examSet.holdingSource");
  if (!source) return null;
  return <span className="mt-0.5 block text-sm text-muted-foreground">{t(source)}</span>;
}
