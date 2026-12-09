import { AppShell } from "@/app/AppShell";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { ButtonLink } from "@/presentation/components/ui/Button";
import { Msg } from "@/presentation/components/Msg";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";

/**
 * 全站 404：網址打錯、或頁面呼叫 notFound()（例如打開不能考的考卷，#335）都用這頁。
 * 不說是哪一種原因，不透露東西存不存在。
 * not-found 沒有 generateMetadata：頁籤標題由 DocumentTitle 設定。
 */
export default function NotFound() {
  return (
    <AppShell>
      <Page width="sm">
        <DocumentTitle id="notFound.title" />
        <PageHeader
          title={<Msg id="notFound.title" />}
          description={<Msg id="notFound.body" />}
        />
        <ButtonLink href="/exam">
          <Msg id="notFound.backToExams" />
        </ButtonLink>
      </Page>
    </AppShell>
  );
}
