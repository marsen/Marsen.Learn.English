import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Page } from "@/presentation/components/ui/Page";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { ExamRunner } from "@/presentation/components/exam/ExamRunner";
import { FixedLocale } from "@/presentation/components/LocaleProvider";
import { EXAM_LOCALE } from "@/domain/i18n/locale";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { readGuestId } from "@/infrastructure/auth/guestKey";
import { notFound, redirect } from "next/navigation";
import { openExam } from "@/infrastructure/di/examSetContainer";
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
  // 能不能看在 OpenExam 判斷：路人開非公開考卷先去登入；登入後不能考一律錯誤頁（不分不存在或沒權限）。
  // 開始後題組被下架、刪除：自己還有一場在考就只讓瀏覽器續交（#345）
  const result = await openExam().execute({
    actor,
    guestId: actor ? null : await readGuestId(),
    setId,
  });
  if (!result.ok) {
    if (result.reason === "login")
      redirect(`/login?redirect=${encodeURIComponent(`/exam/${setId}`)}`);
    notFound();
  }
  const exam = result.exam;

  return (
    <Page>
      <DocumentTitle id="exam.metaTitle" />
      {/* 考試介面（說明、作答中、交卷確認）固定英文，不跟語言切換走（#341）；網站頂列、頁籤標題照常切換 */}
      <FixedLocale locale={EXAM_LOCALE}>
        <ExamRunner
          setId={setId}
          title={exam.title}
          overview={{
            minutes: Math.max(1, Math.round(exam.totalSeconds / 60)),
            questions: exam.questionCount,
            sections: Math.max(1, exam.sections.length),
          }}
          canStart={result.canStart}
          audioUrl={`/exam/${setId}/audio`}
          start={startExamAction.bind(null, setId)}
          submit={submitExamAction}
        />
      </FixedLocale>
    </Page>
  );
}
