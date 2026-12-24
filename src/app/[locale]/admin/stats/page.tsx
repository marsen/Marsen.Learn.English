import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { Msg } from "@/presentation/components/Msg";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { MonthlyStats } from "@/presentation/components/admin/MonthlyStats";
import { requirePermission } from "@/infrastructure/auth/currentAccount";
import { getMonthlyStats } from "@/infrastructure/di/statsContainer";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("stats");
  return { title: t("title"), robots: { index: false } };
}

export default async function StatsPage() {
  const actor = await requirePermission("setExamAccess", "/admin/stats");
  const view = await getMonthlyStats().execute({ actor });
  if (!view) notFound();

  return (
    <Page width="lg">
      <DocumentTitle id="stats.title" />
      <PageHeader
        title={<Msg id="stats.title" />}
        description={<Msg id="stats.description" />}
      />
      <MonthlyStats view={view} />
    </Page>
  );
}
