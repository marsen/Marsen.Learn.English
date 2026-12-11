import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { ButtonLink } from "@/presentation/components/ui/Button";
import { Alert } from "@/presentation/components/ui/Alert";
import { Msg } from "@/presentation/components/Msg";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { ExamSetTable } from "@/presentation/components/admin/ExamSetTable";
import { ExamSetFilterBar } from "@/presentation/components/admin/ExamSetFilterBar";
import { DeletedSetTable } from "@/presentation/components/admin/DeletedSetTable";
import { can } from "@/domain/account/permission";
import { isFilterEmpty } from "@/domain/examSet/examSetFilter";
import { requireAccount } from "@/infrastructure/auth/currentAccount";
import {
  countSetAttempts,
  getTrialExam,
  listDeletedExamSets,
  listExamSets,
} from "@/infrastructure/di/examSetContainer";
import { studioEnabled } from "@/infrastructure/di/studioContainer";
import { deleteExamSetsAction, setExamAccessAction } from "@/app/actions/examSet";
import { bundlePathsAction } from "@/app/actions/studio";
import { LocaleAnchor } from "@/presentation/components/LocaleLink";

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
  // ?deleted=1：已刪除的題組（管理員唯讀，#345）
  if (first(sp.deleted) === "1") {
    const deleted = await listDeletedExamSets().execute({ actor: account });
    if (!deleted) notFound();
    return (
      <Page width="lg">
        <DocumentTitle id="sets.deletedHeading" />
        <PageHeader
          back={{ href: "/admin/sets", label: <Msg id="sets.backToList" /> }}
          title={<Msg id="sets.deletedHeading" />}
          description={<Msg id="sets.deletedHint" />}
        />
        <DeletedSetTable sets={deleted} />
      </Page>
    );
  }
  const view = await listExamSets().execute({
    actor: account,
    query: {
      status: first(sp.status),
      ai: first(sp.ai),
      access: first(sp.access),
      q: first(sp.q),
    },
  });
  if (!view) notFound();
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
            <div className="flex gap-2">
              <ButtonLink href="/admin/sets?deleted=1" size="sm" variant="secondary">
                <Msg id="sets.deletedLink" />
              </ButtonLink>
              <ButtonLink href="/admin/sets/upload" size="sm">
                <Msg id="sets.upload" />
              </ButtonLink>
            </div>
          )
        }
      />
      {canSetAccess &&
        (trial ? (
          <p className="mb-4 text-sm text-muted-foreground">
            <Msg id="sets.trialLabel" />{" "}
            <LocaleAnchor
              href={`/admin/sets/${trial.setId}`}
              className="font-mono text-primary underline"
            >
              {trial.setId}
            </LocaleAnchor>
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
        bundlePathsAction={editable ? bundlePathsAction : undefined}
      />
    </Page>
  );
}
