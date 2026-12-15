"use client";

import { useTranslations } from "next-intl";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { ButtonLink } from "@/presentation/components/ui/Button";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";

/**
 * 登入後打開不能考的考卷（OpenExam 回 unlisted／missing／notFound）：明講不能考，給回考卷清單的路，不丟錯誤頁。
 * - unlisted：老師、管理員打開下架的考卷 → 說下架了，多一個直接去這份審稿頁的按鈕（下架的照樣能審）
 * - missing：老師、管理員打開不存在的 → 說沒有這個編號
 * - 其他（學生）：不分不存在、下架、沒擁有（#335），只說這張現在不能考
 * 跟網站語言走（不是考試介面，不固定英文）。
 */
export function ExamUnavailable({
  setId,
  reason,
}: {
  setId: string;
  reason: "unlisted" | "missing" | "notFound";
}) {
  const unlisted = reason === "unlisted";
  const body =
    reason === "unlisted"
      ? "unlistedBody"
      : reason === "missing"
        ? "missingBody"
        : "body";
  const t = useTranslations("exam.unavailable");
  return (
    <Page width="sm">
      <DocumentTitle id="exam.unavailable.title" />
      <div data-exam-unavailable={reason}>
        <PageHeader title={t("title")} description={t(body)} />
        <div className="flex flex-wrap gap-3">
          <ButtonLink href="/exam">{t("toExams")}</ButtonLink>
          {unlisted && (
            <ButtonLink
              href={`/admin/sets/${encodeURIComponent(setId)}`}
              variant="secondary"
            >
              {t("toSets")}
            </ButtonLink>
          )}
        </div>
      </div>
    </Page>
  );
}
