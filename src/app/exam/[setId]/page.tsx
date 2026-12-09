import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { Page } from "@/presentation/components/ui/Page";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { ExamRunner } from "@/presentation/components/exam/ExamRunner";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { listAvailableExams } from "@/infrastructure/di/examSetContainer";
import { startExamAction, submitExamAction } from "@/app/actions/exam";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("exam");
  return { title: t("metaTitle"), robots: { index: false } };
}

export default async function ExamPage({
  params,
}: {
  params: Promise<{ setId: string }>;
}) {
  const { setId } = await params;
  const actor = await getCurrentAccount();
  // 決定這頁能不能打開；真正的權限檢查在 StartExam
  const exam = (await listAvailableExams().execute({ actor })).find(
    (e) => e.setId === setId,
  );
  // 不能考的考卷（不存在、下架、未合格、沒開放給你）一律 404，不說原因（#335）
  if (!exam) notFound();

  return (
    <Page>
      <DocumentTitle id="exam.metaTitle" />
      <ExamRunner
        setId={setId}
        overview={{
          minutes: Math.max(1, Math.round(exam.totalSeconds / 60)),
          questions: exam.questionCount,
          sections: Math.max(1, exam.sections.length),
        }}
        audioUrl={`/exam/${setId}/audio`}
        start={startExamAction.bind(null, setId)}
        submit={submitExamAction}
      />
    </Page>
  );
}
