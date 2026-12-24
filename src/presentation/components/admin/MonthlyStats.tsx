"use client";

import { useTranslations } from "next-intl";
import type { MonthlyStatsView } from "@/application/stats/getMonthlyStats";
import { EmptyState } from "@/presentation/components/ui/EmptyState";
import { Table, Td, Th, Tr } from "@/presentation/components/ui/Table";

const percent = (rate: number | null) =>
  rate === null ? "—" : `${Number((rate * 100).toFixed(1))}%`;

/** 每月統計（#402）：每月一列、每月每份考卷一列，新的在前，唯讀。 */
export function MonthlyStats({ view }: { view: MonthlyStatsView }) {
  const t = useTranslations("stats");
  if (view.months.length === 0) return <EmptyState>{t("empty")}</EmptyState>;
  return (
    <div className="grid gap-10">
      <section>
        <h2 className="mb-3 text-lg font-semibold">{t("monthsHeading")}</h2>
        <Table
          head={
            <>
              <Th>{t("colMonth")}</Th>
              <Th align="right">{t("colStarted")}</Th>
              <Th align="right">{t("colSubmitted")}</Th>
              <Th align="right">{t("colBrowsers")}</Th>
              <Th align="right">{t("colAverage")}</Th>
              <Th align="right">{t("colPerfect")}</Th>
              <Th align="right">{t("colLoginSent")}</Th>
              <Th align="right">{t("colLoginUsed")}</Th>
            </>
          }
        >
          {view.months.map((m) => (
            <Tr key={m.month}>
              <Td className="whitespace-nowrap">{m.month}</Td>
              <Td align="right">{m.started}</Td>
              <Td align="right">{m.submitted}</Td>
              <Td align="right">{m.guestBrowsers}</Td>
              <Td align="right">{percent(m.averageRate)}</Td>
              <Td align="right">{m.perfect}</Td>
              <Td align="right">{m.loginSent}</Td>
              <Td align="right">{m.loginUsed}</Td>
            </Tr>
          ))}
        </Table>
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold">{t("setsHeading")}</h2>
        {view.sets.length === 0 ? (
          <EmptyState>{t("setsEmpty")}</EmptyState>
        ) : (
          <Table
            head={
              <>
                <Th>{t("colMonth")}</Th>
                <Th>{t("colSet")}</Th>
                <Th align="right">{t("colStarted")}</Th>
                <Th align="right">{t("colSubmitted")}</Th>
                <Th align="right">{t("colAverage")}</Th>
                <Th align="right">{t("colPerfect")}</Th>
              </>
            }
          >
            {view.sets.map((s) => (
              <Tr key={`${s.month} ${s.setId}`}>
                <Td className="whitespace-nowrap">{s.month}</Td>
                <Td>{s.title ?? s.setId}</Td>
                <Td align="right">{s.started}</Td>
                <Td align="right">{s.submitted}</Td>
                <Td align="right">{percent(s.averageRate)}</Td>
                <Td align="right">{s.perfect}</Td>
              </Tr>
            ))}
          </Table>
        )}
      </section>

      <div className="grid gap-1 text-sm text-muted-foreground">
        <p>{t("guestNote")}</p>
        <p>{t("submittedNote")}</p>
      </div>
    </div>
  );
}
