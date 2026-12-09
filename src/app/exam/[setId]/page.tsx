import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Page } from "@/presentation/components/ui/Page";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { RichMsg } from "@/presentation/components/RichMsg";
import { ExamRunner } from "@/presentation/components/exam/ExamRunner";
import { FixedLocale } from "@/presentation/components/LocaleProvider";
import { EXAM_LOCALE } from "@/domain/i18n/locale";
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
  // 只用來決定要不要顯示「開始考試」；真正的權限檢查在 StartExam
  const exam = (await listAvailableExams().execute({ actor })).find(
    (e) => e.setId === setId,
  );

  return (
    <Page>
      <DocumentTitle id="exam.metaTitle" />
      {exam ? (
        // 考試介面（說明、作答中、交卷確認）固定英文，不跟語言切換走（#341）；網站頂列、頁籤標題照常切換
        <FixedLocale locale={EXAM_LOCALE}>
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
        </FixedLocale>
      ) : (
        <p>
          <RichMsg id={actor ? "exam.errors.unavailable" : "exam.unavailableGuest"} />
        </p>
      )}
    </Page>
  );
}
