"use client";

import { useTranslations } from "next-intl";
import type { AvailableExam } from "@/application/exam/examResult";
import { EmptyState } from "@/presentation/components/ui/EmptyState";
import { LocaleAnchor } from "@/presentation/components/LocaleLink";
import { HoldingSourceLabel, PublicLabel } from "./HoldingSourceLabel";
import { NewBadge } from "./NewBadge";

/**
 * 考卷列表。每張卡片由上到下（#388，手機、電腦同一種排法）：
 * 1. 標籤：學生擁有的寫怎麼來的（#385，開考後也留著）；沒有出處的公開考卷寫「公開」；都不是就沒有這一列
 * 2. 標題；很長、沒空格的標題也會斷行，不撐出水平捲軸
 * 3. 完整考卷寫幾段幾題，單段考卷寫 Section 1
 * 4. 登入的人考過的，寫考過幾次、最高分（完整考卷寫最高級分）
 * 發放規則送的、還沒開考過的，右上角標「新」（#370），跟標籤同一列；沒有標籤時跟標題同一列。
 */
export function ExamList({
  exams,
  newSetIds = [],
}: {
  exams: AvailableExam[];
  newSetIds?: string[];
}) {
  const t = useTranslations();
  if (exams.length === 0) return <EmptyState>{t("examList.empty")}</EmptyState>;
  return (
    <ul className="grid gap-3">
      {exams.map((e) => {
        const label = labelOf(e);
        const badge = newSetIds.includes(e.setId) && <NewBadge />;
        return (
          <li key={e.setId}>
            <LocaleAnchor
              href={`/exam/${e.setId}`}
              className="block rounded-xl border border-border bg-surface px-4 py-3"
            >
              {label && (
                <span className="mb-1.5 flex items-center justify-between gap-2">
                  {label}
                  {badge}
                </span>
              )}
              <span className="flex items-start justify-between gap-3">
                <span className="min-w-0 text-lg font-semibold wrap-anywhere text-heading">
                  {e.title}
                </span>
                {!label && badge && <span className="mt-1 flex shrink-0">{badge}</span>}
              </span>
              <span className="mt-0.5 block text-sm text-muted-foreground">
                {e.sections.length > 0
                  ? t("examList.fullExam", {
                      sections: e.sections.length,
                      count: e.questionCount,
                    })
                  : t("examList.singleSection", { count: e.questionCount })}
              </span>
              {e.mine && (
                <span className="mt-1 block text-sm text-primary">
                  {e.mine.bestBand !== null
                    ? t("examList.takenBand", {
                        count: e.mine.count,
                        band: e.mine.bestBand.toFixed(1),
                        score: e.mine.bestScore,
                        total: e.mine.total,
                      })
                    : t("examList.taken", {
                        count: e.mine.count,
                        score: e.mine.bestScore,
                        total: e.mine.total,
                      })}
                </span>
              )}
            </LocaleAnchor>
          </li>
        );
      })}
    </ul>
  );
}

/** 卡片最上面的標籤：有出處只寫出處，沒有出處的公開考卷寫「公開」，其他沒有 */
function labelOf(e: AvailableExam) {
  if (e.source) return <HoldingSourceLabel source={e.source} />;
  if (e.access === "public") return <PublicLabel />;
  return null;
}
