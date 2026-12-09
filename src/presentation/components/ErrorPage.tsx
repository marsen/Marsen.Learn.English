"use client";

import { useTranslations } from "next-intl";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { ButtonLink } from "@/presentation/components/ui/Button";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";

/**
 * 全站共用的錯誤頁內容（#335）：商業規則處理不了的情況都用這個畫面。
 * 不寫代碼、不寫原因（不分不存在、沒權限），只給回考卷清單和首頁的路。
 * 按鈕用 md（高 44px），手機上兩顆會換行排，不會橫向捲動。
 */
export function ErrorPage() {
  return (
    <Page width="sm">
      <ErrorContent />
    </Page>
  );
}

/** 錯誤頁的內容（不含外框）：已經在 <Page> 裡的畫面（例如考試頁按開始失敗）直接換成這個 */
export function ErrorContent() {
  const t = useTranslations("errorPage");
  return (
    <>
      <DocumentTitle id="errorPage.title" />
      <PageHeader title={t("title")} description={t("body")} />
      <div className="flex flex-wrap gap-3">
        <ButtonLink href="/exam">{t("toTests")}</ButtonLink>
        <ButtonLink href="/" variant="secondary">
          {t("home")}
        </ButtonLink>
      </div>
    </>
  );
}
