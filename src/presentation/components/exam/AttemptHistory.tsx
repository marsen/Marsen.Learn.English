"use client";

import { useLocale, useTranslations } from "next-intl";
import type { AttemptRecord } from "@/application/exam/examResult";
import { EmptyState } from "@/presentation/components/ui/EmptyState";
import { Table, Td, Th, Tr } from "@/presentation/components/ui/Table";
import { formatDateTime, formatFullDateTime } from "@/presentation/lib/format";
import { LocaleAnchor } from "@/presentation/components/LocaleLink";

/** 分數，完整考卷另附級分 */
function Score({ record: r }: { record: AttemptRecord }) {
  const t = useTranslations("history");
  return (
    <>
      <span className="font-medium">
        {r.score} / {r.total}
      </span>
      {r.band !== null && (
        <span className="ml-2 text-primary">
          {t("band", { band: r.band.toFixed(1) })}
        </span>
      )}
    </>
  );
}

/**
 * 我的考試紀錄：日期、考卷、分數（完整考卷另附級分），點進去看完整結果。
 * 電腦是表格；手機（md 以下）一筆一張卡、整張可點，日期用短格式（月/日 時:分），不在表格裡橫捲（#352）。
 */
export function AttemptHistory({ records }: { records: AttemptRecord[] }) {
  const t = useTranslations("history");
  const locale = useLocale();
  if (records.length === 0) {
    return (
      <EmptyState>
        {t.rich("empty", {
          link: (chunks) => (
            <LocaleAnchor href="/exam" className="text-primary underline">
              {chunks}
            </LocaleAnchor>
          ),
        })}
      </EmptyState>
    );
  }
  return (
    <>
      <ul className="grid gap-3 md:hidden">
        {records.map((r) => (
          <li key={r.attemptId}>
            <LocaleAnchor
              href={`/exam/result/${r.attemptId}`}
              className="block rounded-xl border border-border bg-surface px-4 py-3 transition-colors hover:bg-muted"
            >
              <span className="block break-words">{r.title}</span>
              <span className="mt-1 flex items-baseline justify-between gap-3 text-sm">
                <span className="text-muted-foreground">
                  {formatDateTime(r.submittedAt, locale)}
                </span>
                <span className="whitespace-nowrap">
                  <Score record={r} />
                  <span aria-hidden className="ml-2 text-muted-foreground">
                    →
                  </span>
                </span>
              </span>
            </LocaleAnchor>
          </li>
        ))}
      </ul>
      <div className="hidden md:block">
        <Table
          head={
            <>
              <Th>{t("colSubmitted")}</Th>
              <Th>{t("colExam")}</Th>
              <Th>{t("colScore")}</Th>
              <Th />
            </>
          }
        >
          {records.map((r) => (
            <Tr key={r.attemptId}>
              <Td className="whitespace-nowrap text-muted-foreground">
                {formatFullDateTime(r.submittedAt)}
              </Td>
              <Td>{r.title}</Td>
              <Td className="whitespace-nowrap">
                <Score record={r} />
              </Td>
              <Td>
                <LocaleAnchor
                  href={`/exam/result/${r.attemptId}`}
                  className="text-primary underline"
                >
                  {t("view")}
                </LocaleAnchor>
              </Td>
            </Tr>
          ))}
        </Table>
      </div>
    </>
  );
}
