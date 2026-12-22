import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { Msg } from "@/presentation/components/Msg";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { ExamList } from "@/presentation/components/exam/ExamList";
import { GuestHint } from "@/presentation/components/exam/GuestHint";
import { InviteCard } from "@/presentation/components/exam/InviteCard";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { getNewExams, listAvailableExams } from "@/infrastructure/di/examSetContainer";
import { getMyInviteCode } from "@/infrastructure/di/inviteContainer";
import { env } from "@/infrastructure/config/env";
import { absoluteUrl, asLocale, seoMetadata } from "@/app/lib/seo";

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
  // 「新」標籤（#370）：清單先跑完發放規則，再讀才看得到剛送的
  const fresh = actor ? await getNewExams().execute({ actor }) : null;

  // 邀請朋友（#354）：不能邀請的（路人、純老師、純管理員）回 null、不產生碼。連結不帶語言，照朋友的語言開
  const inviteCode = await getMyInviteCode().execute({ actor });

  return (
    <Page width="sm">
      <DocumentTitle id="examList.metaTitle" />
      <PageHeader title={<Msg id="examList.title" />} />
      {inviteCode && (
        <InviteCard
          url={absoluteUrl(env.siteUrl, `/invite/${inviteCode}`)}
          max={env.inviteGrantMax}
        />
      )}
      <ExamList exams={exams} newSetIds={fresh?.exams.map((e) => e.setId)} />
      {!actor && <GuestHint />}
    </Page>
  );
}
