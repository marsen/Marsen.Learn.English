import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { ButtonLink } from "@/presentation/components/ui/Button";
import { Alert } from "@/presentation/components/ui/Alert";
import { Msg } from "@/presentation/components/Msg";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { ExamSetTable } from "@/presentation/components/admin/ExamSetTable";
import { ExamSetFilterBar } from "@/presentation/components/admin/ExamSetFilterBar";
import { can } from "@/domain/account/permission";
import { isFilterEmpty } from "@/domain/examSet/examSetFilter";
import { requireAccount } from "@/infrastructure/auth/currentAccount";
import {
  countSetAttempts,
  getTrialExam,
  listExamSets,
} from "@/infrastructure/di/examSetContainer";
import { studioEnabled } from "@/infrastructure/di/studioContainer";
import { deleteExamSetsAction, setExamAccessAction } from "@/app/actions/examSet";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("sets");
  return { title: t("title"), robots: { index: false } };
}

type SearchParams = Record<string, string | string[] | undefined>;

/** 同一個參數出現好幾次時取第一個 */
const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

export default async function ExamSetsPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const account = await requireAccount("/admin/sets");
  const sp = await searchParams;
  const view = await listExamSets().execute({
    actor: account,
    query: {
      status: first(sp.status),
      ai: first(sp.ai),
      access: first(sp.access),
      q: first(sp.q),
    },
  });
  if (!view) redirect("/admin?denied=1");
  // 公開題組（免費試卷）只有管理員能設，提示也只給管理員看
  const canSetAccess = can(account.roles, "setExamAccess");
  // 本機工作室開著、而且是管理員：多一欄「修改」，頁面寬一級才不會擠（#291）
  const editable = studioEnabled && can(account.roles, "useStudio");
  const [trial, attemptCounts] = await Promise.all([
    canSetAccess ? getTrialExam().execute() : null,
    // 只有管理員拿得到（老師是 null），拿得到才能勾選刪除
    countSetAttempts().execute({
      actor: account,
      setIds: view.sets.map((s) => s.setId),
    }),
  ]);
  return (
    <Page width={editable ? "xl" : "lg"}>
      <DocumentTitle id="sets.title" />
      <PageHeader
        title={<Msg id="sets.title" />}
        actions={
          can(account.roles, "uploadSets") && (
            <ButtonLink href="/admin/sets/upload" size="sm">
              <Msg id="sets.upload" />
            </ButtonLink>
          )
        }
      />
      {canSetAccess &&
        (trial ? (
          <p className="mb-4 text-sm text-muted-foreground">
            <Msg id="sets.trialLabel" />{" "}
            <a
              href={`/admin/sets/${trial.setId}`}
              className="font-mono text-primary underline"
            >
              {trial.setId}
            </a>
          </p>
        ) : (
          <Alert tone="error" className="mb-4">
            <Msg id="sets.noTrialWarning" />
          </Alert>
        ))}
      <ExamSetFilterBar filter={view.filter} count={view.sets.length} />
      <ExamSetTable
        sets={view.sets}
        filtered={!isFilterEmpty(view.filter)}
        setAccessAction={canSetAccess ? setExamAccessAction : undefined}
        publicSetId={trial?.setId}
        deleteAction={attemptCounts ? deleteExamSetsAction : undefined}
        attemptCounts={attemptCounts ?? undefined}
        editable={editable}
      />
    </Page>
  );
}
