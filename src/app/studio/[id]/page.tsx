import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { Alert } from "@/presentation/components/ui/Alert";
import { Msg } from "@/presentation/components/Msg";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { ReviewMeta } from "@/presentation/components/admin/ReviewMeta";
import { StudioSetView } from "@/presentation/components/studio/StudioSetView";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { getStudioSet } from "@/infrastructure/di/studioContainer";
import { studioCommandAction } from "@/app/actions/studio";
import { leaveIfDenied } from "../gate";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("studio");
  return { title: t("setTitle"), robots: { index: false } };
}

/** 工作室的一套題組（或完整考卷）：審題、逐片播放、重錄、選版、打包、聽錄音作答 */
export default async function StudioSetPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const account = await getCurrentAccount();
  const result = await getStudioSet().execute({ actor: account, id });
  leaveIfDenied(result, `/studio/${id}`);
  if (!result.ok) {
    if (result.reason === "noSuchSet") notFound();
    return null; // 找不到資料夾：外框（layout）已經顯示位置
  }
  const back = { href: "/studio", label: <Msg id="studio.back" /> };
  if (!result.view)
    return (
      <Page width="lg">
        <PageHeader back={back} title={id} />
        <Alert
          tone="error"
          items={result.problems.map((p) => `${p.path || "(root)"}: ${p.message}`)}
        />
      </Page>
    );
  const view = result.view;
  const version = view.audioVersion ?? "none";
  return (
    <Page width="lg">
      <DocumentTitle id="studio.setTitle" />
      <PageHeader
        back={back}
        title={view.review?.set.title ?? id}
        description={
          view.review && (
            <ReviewMeta
              setId={id}
              questionCount={view.review.set.questionCount}
              reviewedAt={null}
              fullExam={view.review.fullPaper !== null}
            />
          )
        }
      />
      <StudioSetView
        view={view}
        audioUrl={`/studio/${id}/audio?v=${version}`}
        takeUrlBase={`/studio/${id}/takes`}
        version={version}
        accountId={account?.id ?? ""}
        run={studioCommandAction}
      />
    </Page>
  );
}
