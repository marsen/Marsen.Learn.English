"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import type { StudioFormatProblem, StudioItem } from "@/application/studio/studioView";
import { Alert } from "@/presentation/components/ui/Alert";
import { EmptyState } from "@/presentation/components/ui/EmptyState";

/** 工作室首頁：只列完整考卷的名稱，點進去再做事（Marsen 2026-12-06） */
export function StudioList({
  items,
  problems,
}: {
  items: StudioItem[] | null;
  problems: StudioFormatProblem[];
}) {
  const t = useTranslations("studio.list");
  if (items === null)
    return (
      <Alert
        tone="error"
        items={[
          t("invalid"),
          ...problems.map((p) => `${p.path || "(root)"}: ${p.message}`),
        ]}
      />
    );
  const exams = items.filter((i) => i.kind === "exam");
  if (exams.length === 0) return <EmptyState>{t("empty")}</EmptyState>;
  return (
    <ul className="flex flex-col gap-2">
      {exams.map((i) => (
        <li key={i.id}>
          <Link
            href={`/studio/${i.id}`}
            className="font-semibold text-primary-hover underline"
          >
            {i.title}
          </Link>
        </li>
      ))}
    </ul>
  );
}
