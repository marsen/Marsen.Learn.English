"use client";

import type { ReactNode } from "react";
import { LocaleLink } from "@/presentation/components/LocaleLink";
import type { NewExamsView } from "@/application/collection/newExams";
import type { StudentDashboardView } from "@/application/dashboard/studentDashboard";
import { useTranslations } from "next-intl";
import { examSetLabel } from "@/presentation/lib/examSetLabels";
import { ButtonLink } from "@/presentation/components/ui/Button";
import { EmptyState } from "@/presentation/components/ui/EmptyState";
import { LocalTime } from "@/presentation/components/ui/LocalTime";
import { HoldingSourceLabel } from "@/presentation/components/exam/HoldingSourceLabel";
import { NewBadge } from "@/presentation/components/exam/NewBadge";

/**
 * 成績卡：上面一行說明，下面大字。
 * 手機（sm 以下）沒有自己的框，三張排在 StatGroup 的同一張卡裡；電腦各自一張卡。
 */
function StatCard({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0 max-sm:p-3 sm:rounded-2xl sm:border sm:border-border sm:bg-surface sm:p-5">
      <p className="text-xs text-muted-foreground sm:text-sm">{label}</p>
      <p className="mt-1 text-xl font-bold sm:text-3xl">{children}</p>
    </div>
  );
}

/** 一組三張成績卡：手機併成一張卡內橫排三格（一屏看得到主要數字，#352），電腦照舊三張卡 */
function StatGroup({ children }: { children: ReactNode }) {
  return (
    <div className="grid grid-cols-3 max-sm:divide-x max-sm:divide-border max-sm:rounded-2xl max-sm:border max-sm:border-border max-sm:bg-surface sm:col-span-3 sm:gap-4">
      {children}
    </div>
  );
}

/** 數字後面的單位、附註：手機縮小 */
const UNIT = "text-sm font-medium sm:text-base";

function CountCard({ count }: { count: number }) {
  const ts = useTranslations("studentDashboard");
  return (
    <StatCard label={ts("attempts")}>
      {count} <span className={UNIT}>{ts("timesUnit", { count })}</span>
    </StatCard>
  );
}

/** 每週送（#370）：下一份新考卷什麼時候到；擁有全部時說新考卷上架後再送。不顯示還有幾份 */
function NextGrantNote({ next }: { next: StudentDashboardView["nextGrant"] }) {
  const ts = useTranslations("studentDashboard");
  if (!next) return null;
  return (
    <p className="mt-4 text-sm text-muted-foreground">
      {next.kind === "next"
        ? ts.rich("nextGrant", { time: () => <LocalTime value={next.at} format="day" /> })
        : ts("allOwned")}
    </p>
  );
}

const pct = (score: number, total: number) =>
  total > 0 ? Math.round((score / total) * 100) : 0;

/**
 * 學生總覽：繼續練習（含下一份新考卷何時到）、還有幾張沒考、我的成績、最常錯的題型。
 * 我的成績：完整考卷看級分、Section 1 單段看答對率，分開算不混在一起（#337）；只考過一種就不加小標。
 */
export function StudentDashboard({
  view,
  newExams = [],
}: {
  view: StudentDashboardView;
  /** 發放規則送的、還沒開考的（#370）：推薦的那張是的話標「新」和怎麼來的（#385） */
  newExams?: NewExamsView["exams"];
}) {
  const t = useTranslations();
  const ts = useTranslations("studentDashboard");
  const rec = view.recommendation;
  const recNew = newExams.find((e) => e.setId === rec?.setId);

  return (
    <section className="mt-6 grid gap-8 sm:gap-10">
      {/* 繼續練習；手機上「還沒考」縮成推薦卡下方一行 */}
      <div className="grid gap-3 sm:grid-cols-3 sm:gap-4">
        <div className="rounded-2xl border border-primary/40 bg-primary-soft/40 p-5 sm:col-span-2 sm:p-6">
          {rec ? (
            <>
              <p className="text-sm text-primary-hover">
                {rec.reason === "new" ? ts("recommendNew") : ts("recommendRetry")}
              </p>
              {recNew?.source && (
                <div className="mt-2">
                  <HoldingSourceLabel source={recNew.source} />
                </div>
              )}
              <p className="mt-1 flex items-start gap-2 text-2xl font-bold text-heading">
                <span className="min-w-0 wrap-anywhere">{rec.title}</span>
                {recNew && (
                  <span className="mt-1.5 flex">
                    <NewBadge />
                  </span>
                )}
              </p>
              <p className="mt-1 text-sm text-muted-foreground">
                {ts("questionCount", { count: rec.questionCount })}
                {rec.bestBand !== null
                  ? ts("bestBand", { band: rec.bestBand.toFixed(1) })
                  : rec.bestPercent !== null &&
                    ts("bestScore", { percent: rec.bestPercent })}
              </p>
              <ButtonLink href={`/exam/${rec.setId}`} touch className="mt-4">
                {rec.reason === "new" ? ts("start") : ts("retry")}
              </ButtonLink>
            </>
          ) : (
            <p className="text-muted-foreground">{ts("noExams")}</p>
          )}
          <NextGrantNote next={view.nextGrant} />
        </div>
        <LocaleLink
          href="/exam"
          className="flex min-h-11 flex-wrap items-baseline gap-x-2 rounded-2xl border border-border bg-surface px-4 py-3 transition-colors hover:bg-muted sm:block sm:p-6"
        >
          <p className="text-sm text-muted-foreground">{ts("notTaken")}</p>
          <p className="font-bold sm:mt-1 sm:text-5xl">
            {view.notTakenCount}{" "}
            <span className="font-medium sm:text-lg">
              {ts("papersUnit", { count: view.notTakenCount })}
            </span>
          </p>
          <p className="ml-auto text-sm text-primary sm:mt-2">
            {view.notTakenCount > 0 ? ts("challenge") : ts("viewAll")}
          </p>
        </LocaleLink>
      </div>

      {/* 我的成績 */}
      <div>
        <h2 className="mb-3 text-lg font-semibold">{ts("scoresHeading")}</h2>
        {view.attemptCount === 0 ? (
          <EmptyState>{ts("scoresEmpty")}</EmptyState>
        ) : (
          <div className="grid gap-4 sm:grid-cols-3">
            {view.fullExams && (
              <>
                {view.sectionPractice && (
                  <h3 className="font-semibold sm:col-span-3">
                    {ts("fullExamsHeading")}
                  </h3>
                )}
                <StatGroup>
                  <CountCard count={view.fullExams.count} />
                  <StatCard label={ts("averageBand")}>
                    {view.fullExams.averageBand.toFixed(1)}
                    <span
                      className={`block text-muted-foreground sm:ml-2 sm:inline ${UNIT}`}
                    >
                      {ts("bestBandNote", { band: view.fullExams.bestBand.toFixed(1) })}
                    </span>
                  </StatCard>
                  <StatCard label={ts("latestBand")}>
                    {view.fullExams.latestBand.toFixed(1)}
                  </StatCard>
                </StatGroup>
              </>
            )}
            {view.sectionPractice && (
              <>
                {view.fullExams && (
                  <h3 className="font-semibold sm:col-span-3">
                    {ts("sectionPracticeHeading")}
                  </h3>
                )}
                <StatGroup>
                  <CountCard count={view.sectionPractice.count} />
                  <StatCard label={ts("average")}>
                    {view.sectionPractice.averagePercent}
                    <span className={UNIT}>%</span>
                  </StatCard>
                  <StatCard label={ts("latest")}>
                    {view.sectionPractice.latest.score}
                    <span className={UNIT}> / {view.sectionPractice.latest.total}</span>
                  </StatCard>
                </StatGroup>
              </>
            )}

            <div className="rounded-2xl border border-border bg-surface p-5 sm:col-span-3">
              <p className="mb-4 text-sm text-muted-foreground">
                {ts("recentN", { count: view.recent.length })}
              </p>
              <ol className="flex h-40 items-end gap-3">
                {view.recent.map((r) => {
                  const p = pct(r.score, r.total);
                  return (
                    <li
                      key={r.attemptId}
                      className="flex h-full max-w-20 flex-1 flex-col justify-end"
                    >
                      <LocaleLink
                        href={`/exam/result/${r.attemptId}`}
                        title={
                          r.band !== null
                            ? ts("barTitleBand", {
                                title: r.title ?? t("common.deletedSet"),
                                score: r.score,
                                total: r.total,
                                band: r.band.toFixed(1),
                              })
                            : ts("barTitle", {
                                title: r.title ?? t("common.deletedSet"),
                                score: r.score,
                                total: r.total,
                              })
                        }
                        className="group flex h-full flex-col justify-end"
                      >
                        <span className="mb-1 text-center text-xs font-semibold">
                          {r.band !== null ? r.band.toFixed(1) : `${p}%`}
                        </span>
                        <span
                          className="block rounded-t-md bg-accent transition-opacity group-hover:opacity-80"
                          style={{ height: `${Math.max(p, 3)}%` }}
                        />
                        <span className="mt-1 text-center text-xs text-muted-foreground">
                          <LocalTime value={r.submittedAt} format="day" />
                        </span>
                      </LocaleLink>
                    </li>
                  );
                })}
              </ol>
            </div>
          </div>
        )}
      </div>

      {/* 最常錯的題型 */}
      {view.weakTraps.length > 0 && (
        <div>
          <h2 className="mb-1 text-lg font-semibold">{ts("weakHeading")}</h2>
          <p className="mb-3 text-sm text-muted-foreground">{ts("weakHint")}</p>
          <ul className="grid gap-3 sm:grid-cols-3">
            {view.weakTraps.map((w) => (
              <li
                key={w.trap}
                className="rounded-2xl border border-border bg-surface p-5"
              >
                <p className="font-semibold">{examSetLabel(t, "trap", w.trap)}</p>
                <p className="mt-1 text-sm text-muted-foreground">
                  {ts.rich("weakStat", {
                    wrong: w.wrong,
                    seen: w.seen,
                    b: (chunks) => <b className="text-destructive">{chunks}</b>,
                  })}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
