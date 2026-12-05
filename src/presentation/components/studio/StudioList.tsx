"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import type { StudioFormatProblem, StudioItem } from "@/application/studio/studioView";
import { Alert } from "@/presentation/components/ui/Alert";
import { EmptyState } from "@/presentation/components/ui/EmptyState";
import { Table, Td, Th, Tr } from "@/presentation/components/ui/Table";

/** 工作室首頁：出題資料夾裡的題組和完整考卷，點進去審題、重錄、打包 */
export function StudioList({
  items,
  problems,
}: {
  items: StudioItem[] | null;
  problems: StudioFormatProblem[];
}) {
  const t = useTranslations("studio.list");
  const ts = useTranslations("studio");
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
  if (items.length === 0) return <EmptyState>{t("empty")}</EmptyState>;
  return (
    <Table
      head={
        <>
          <Th>{t("id")}</Th>
          <Th>{t("kind")}</Th>
          <Th>{t("status")}</Th>
          <Th>{t("slices")}</Th>
          <Th>{t("bundle")}</Th>
          <Th>{t("updatedAt")}</Th>
        </>
      }
    >
      {items.map((i) => (
        <Tr key={`${i.kind}-${i.id}`}>
          <Td>
            <Link
              href={`/studio/${i.id}`}
              className="font-semibold text-primary-hover underline"
            >
              {i.id}
            </Link>
            {i.kind === "exam" && i.sections.length > 0 && (
              <div className="text-xs text-muted-foreground">
                {i.sections.filter(Boolean).join(", ")}
              </div>
            )}
          </Td>
          <Td>{t(`kindName.${i.kind}`)}</Td>
          <Td>{i.status ?? "—"}</Td>
          <Td>{i.kind === "exam" ? "—" : i.slices ? t("slicesYes") : t("slicesOld")}</Td>
          <Td>{ts(`bundle.state.${i.bundle}`)}</Td>
          <Td className="whitespace-nowrap">
            {i.updatedAt ? i.updatedAt.replace("T", " ").slice(0, 16) : "—"}
          </Td>
        </Tr>
      ))}
    </Table>
  );
}
