import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { Msg } from "@/presentation/components/Msg";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { ExamList } from "@/presentation/components/exam/ExamList";
import { GuestHint } from "@/presentation/components/exam/GuestHint";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { listAvailableExams } from "@/infrastructure/di/examSetContainer";
import { env } from "@/infrastructure/config/env";
import { asLocale, seoMetadata } from "@/app/lib/seo";

/** 可收錄（#360）：路人看到的是公開考卷清單 */
export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const locale = asLocale((await params).locale);
  const t = await getTranslations({ locale });
  return seoMetadata({
    siteUrl: env.siteUrl,
    locale,
    path: "/exam",
    title: t("examList.metaTitle"),
    description: t("examList.metaDescription"),
    siteName: t("common.brand"),
  });
}

export default async function ExamListPage() {
  const actor = await getCurrentAccount();
  const exams = await listAvailableExams().execute({ actor });

  return (
    <Page width="sm">
      <DocumentTitle id="examList.metaTitle" />
      <PageHeader title={<Msg id="examList.title" />} />
      <ExamList exams={exams} />
      {!actor && <GuestHint />}
    </Page>
  );
}
