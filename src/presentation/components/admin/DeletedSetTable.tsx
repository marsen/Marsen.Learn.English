"use client";

import { useTranslations } from "next-intl";
import type { DeletedExamSet } from "@/domain/examSet/examSet";
import { EmptyState } from "@/presentation/components/ui/EmptyState";
import { Table, Td, Th, Tr } from "@/presentation/components/ui/Table";
import { LocalTime } from "@/presentation/components/ui/LocalTime";

/** 已刪除的題組（管理員唯讀，#345）：只列出來，不能復原、不能點進去 */
export function DeletedSetTable({ sets }: { sets: DeletedExamSet[] }) {
  const t = useTranslations("sets");
  if (sets.length === 0) return <EmptyState>{t("deletedEmpty")}</EmptyState>;
  return (
    <Table
      head={
        <>
          <Th>{t("colSet")}</Th>
          <Th>{t("colTitle")}</Th>
          <Th>{t("colDeletedAt")}</Th>
        </>
      }
    >
      {sets.map((s) => (
        <Tr key={s.setId}>
          <Td mono className="whitespace-nowrap">
            {s.setId}
          </Td>
          <Td>{s.title}</Td>
          <Td tone="muted" className="whitespace-nowrap">
            <LocalTime value={s.deletedAt} />
          </Td>
        </Tr>
      ))}
    </Table>
  );
}
