"use client";

import { useTranslations } from "next-intl";
import type { HoldingSource } from "@/domain/collection/holding";

const GIFT = "bg-primary-soft text-primary-hover ring-primary/30";
/** 灰底上用 foreground：muted-foreground 的對比不到 4.5 */
const GRAY = "bg-muted text-foreground ring-border";

/** 每種出處的 emoji 和顏色；加出處時在這裡加一筆，漏了型別檢查會失敗。滿分送要比其他醒目 */
const SOURCE_STYLE: Record<HoldingSource, { emoji: string; color: string }> = {
  signup: { emoji: "🎁", color: GIFT },
  weekly: { emoji: "📅", color: GIFT },
  perfect: { emoji: "⭐", color: "bg-highlight font-semibold text-heading ring-primary" },
  invited: { emoji: "💌", color: GIFT },
  invite: { emoji: "🤝", color: GIFT },
  trial: { emoji: "✍️", color: "bg-accent-soft text-accent-hover ring-accent/30" },
  legacy: { emoji: "📄", color: GRAY },
};

/** 標籤外框：自己佔一行、寬度跟著文字。emoji 只是裝飾，螢幕報讀不念 */
function Tag({ emoji, color, text }: { emoji: string; color: string; text: string }) {
  return (
    <span
      className={`flex w-fit items-center gap-1 rounded-full px-2 py-0.5 text-sm ring-1 ring-inset ${color}`}
    >
      <span aria-hidden="true">{emoji}</span>
      <span>{text}</span>
    </span>
  );
}

/**
 * 這份考卷是怎麼來的（#385、#388）：考卷清單、鈴鐺面板、總覽推薦卡共用，放在標題上面。
 * null（沒擁有、不是學生、來源不認得）什麼都不畫。
 */
export function HoldingSourceLabel({ source }: { source: HoldingSource | null }) {
  const t = useTranslations("examSet.holdingSource");
  if (!source) return null;
  return <Tag {...SOURCE_STYLE[source]} text={t(source)} />;
}

/** 沒有出處的公開考卷（#388）：跟出處同一個位置、同一種外框 */
export function PublicLabel() {
  const t = useTranslations("examSet.access");
  return <Tag emoji="🌐" color={GRAY} text={t("public")} />;
}
