"use client";

import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import type { StudioExamRow } from "@/application/studio/studio";
import type { StudioFormatProblem } from "@/application/studio/studioView";
import { Alert } from "@/presentation/components/ui/Alert";
import { EmptyState } from "@/presentation/components/ui/EmptyState";
import { Table, Td, Th, Tr } from "@/presentation/components/ui/Table";
import { formatDateTime } from "@/presentation/lib/format";

/** 工作室首頁：完整考卷，用編號對上網站（Sets 頁）的名稱和狀態（Marsen 2026-12-06） */
export function StudioList({
  exams,
  problems,
}: {
  exams: StudioExamRow[] | null;
  problems: StudioFormatProblem[];
}) {
  const t = useTranslations("studio.list");
  const ts = useTranslations("sets");
  const locale = useLocale();
  if (exams === null)
    return (
      <Alert
        tone="error"
        items={[
          t("invalid"),
          ...problems.map((p) => `${p.path || "(root)"}: ${p.message}`),
        ]}
      />
    );
  if (exams.length === 0) return <EmptyState>{t("empty")}</EmptyState>;
  return (
    <Table
      head={
        <>
          <Th>{t("id")}</Th>
          <Th>{ts("colTitle")}</Th>
          <Th>{ts("colCount")}</Th>
          <Th>{t("site")}</Th>
          <Th>{ts("colUploaded")}</Th>
        </>
      }
    >
      {exams.map((e) => (
        <Tr key={e.id}>
          <Td className="whitespace-nowrap">{e.id}</Td>
          <Td>
            <Link
              href={`/studio/${e.id}`}
              className="font-semibold text-primary-hover underline"
            >
              {e.title}
            </Link>
          </Td>
          <Td>{e.questionCount ?? "—"}</Td>
          <Td className="whitespace-nowrap">
            {e.site ? ts(`filter.status.${e.site.status}`) : t("notUploaded")}
          </Td>
          <Td className="whitespace-nowrap">
            {e.site ? formatDateTime(e.site.uploadedAt, locale) : "—"}
          </Td>
        </Tr>
      ))}
    </Table>
  );
}
