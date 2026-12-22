"use client";

import { useTranslations } from "next-intl";
import type { AvailableExam } from "@/application/exam/examResult";
import { EmptyState } from "@/presentation/components/ui/EmptyState";
import { LocaleAnchor } from "@/presentation/components/LocaleLink";
import { HoldingSourceLabel } from "./HoldingSourceLabel";
import { NewBadge } from "./NewBadge";

/**
 * 考卷列表。完整考卷寫「完整考卷（4 段・40 題）」，下一行列各段標題，不同套看得出不一樣；
 * 手機（md 以下）題數另起一行、各段標題一段一行，電腦照舊排在標題後、用「・」串起來（#352）。
 * 單段考卷才寫 Section 1。登入的人考過的，再一行寫考過幾次、最高分（完整考卷寫最高級分）。
 * 發放規則送的、還沒開考過的，右邊標「新」（#370）。
 * 學生擁有的，標題下一行寫怎麼來的（#385），開考後「新」沒了也留著。很長、沒空格的標題也會斷行，不撐出水平捲軸。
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
      {exams.map((e) => (
        <li key={e.setId}>
          <LocaleAnchor
            href={`/exam/${e.setId}`}
            className="flex items-start justify-between gap-3 rounded-xl border border-border bg-surface px-4 py-3"
          >
            <span className="min-w-0 wrap-anywhere">
              <span className="block">
                {e.title}
                <span className="mt-0.5 block text-sm text-muted-foreground md:mt-0 md:ml-2 md:inline">
                  {e.sections.length > 0
                    ? t("examList.fullExam", {
                        sections: e.sections.length,
                        count: e.questionCount,
                      })
                    : t("examList.singleSection", { count: e.questionCount })}
                </span>
              </span>
              <HoldingSourceLabel source={e.source} />
              {e.sections.length > 0 && (
                <span className="mt-1 block text-sm break-words text-muted-foreground">
                  {e.sections.map((s, i) => (
                    <span key={s.section} className="block md:inline">
                      {i > 0 && <span className="hidden md:inline">・</span>}
                      {t("examList.sectionTitle", { n: s.section, title: s.title })}
                    </span>
                  ))}
                </span>
              )}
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
            </span>
            {/* 「新」「公開」都有時：手機疊成兩行，標題才不會被擠得太窄 */}
            <span className="flex shrink-0 flex-col items-end gap-1 empty:hidden md:flex-row">
              {newSetIds.includes(e.setId) && <NewBadge />}
              {e.access === "public" && (
                <span className="rounded bg-card px-2 py-0.5 text-xs text-muted-foreground">
                  {t("examSet.access.public")}
                </span>
              )}
            </span>
          </LocaleAnchor>
        </li>
      ))}
    </ul>
  );
}
