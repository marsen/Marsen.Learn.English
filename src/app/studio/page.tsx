import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { Msg } from "@/presentation/components/Msg";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { StudioList } from "@/presentation/components/studio/StudioList";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { listStudioItems } from "@/infrastructure/di/studioContainer";
import { leaveIfDenied } from "./gate";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("studio");
  return { title: t("title"), robots: { index: false } };
}

/** 工作室首頁（#291）：出題資料夾裡的題組和完整考卷 */
export default async function StudioPage() {
  const result = await listStudioItems().execute({ actor: await getCurrentAccount() });
  leaveIfDenied(result, "/studio");
  if (!result.ok) return null; // 找不到資料夾：外框（layout）已經顯示位置
  return (
    <Page width="lg">
      <DocumentTitle id="studio.title" />
      <PageHeader
        title={<Msg id="studio.title" />}
        description={<Msg id="studio.description" />}
      />
      <StudioList
        items={result.items}
        problems={"problems" in result ? result.problems : []}
      />
    </Page>
  );
}
