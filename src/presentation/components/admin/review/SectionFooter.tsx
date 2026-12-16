"use client";

import { useTranslations } from "next-intl";
import { Button } from "@/presentation/components/ui/Button";
import { InfoTip } from "@/presentation/components/ui/InfoTip";
import type { SectionProgress } from "@/presentation/lib/reviewSections";

type Props = {
  progress: SectionProgress;
  /** 這段每題都判過、前一段也完成了 */
  ready: boolean;
  /** 前一段還沒完成（完成要照順序）；null＝不用等 */
  waitFor: number | null;
  /** 有下一段就是段號，最後一段是 null（下一步是總結） */
  next: number | null;
  onComplete: () => void;
};

/**
 * 「這段完成，前往下一段」。這段每題都判過、前一段已完成才按得下；
 * 還缺哪題看錄音列的「下一個待處理」和考卷上的記號。
 */
export function SectionFooter(p: Props) {
  const t = useTranslations("review.flow");
  const common = useTranslations("common");
  const n = p.progress.section;
  const done = p.progress.status === "done";
  return (
    <div data-section-footer={n} className="flex flex-wrap items-center gap-2 text-sm">
      <Button size="sm" disabled={!p.ready} onClick={p.onComplete}>
        {done
          ? p.next === null
            ? t("goSummary")
            : t("goNext", { n: p.next })
          : t("complete", { n })}
      </Button>
      {done && (
        <span className="font-semibold text-accent">✓ {t("sectionDone", { n })}</span>
      )}
      {/* 按鈕停用時滑過去沒有反應，所以說明放在旁邊的 ⓘ */}
      {!p.ready && (
        <InfoTip label={common("moreInfo")}>
          {p.progress.pending > 0 && (
            <span className="block">
              {t("completeHint", { count: p.progress.pending })}
            </span>
          )}
          {p.waitFor !== null && (
            <span className="block">{t("waitFor", { n: p.waitFor })}</span>
          )}
        </InfoTip>
      )}
    </div>
  );
}
