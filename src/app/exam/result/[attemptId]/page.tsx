import type { Metadata } from "next";
import { EXAM_GRACE_SECONDS } from "@/domain/exam/attempt";
import { getTranslations } from "next-intl/server";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { Alert } from "@/presentation/components/ui/Alert";
import { Msg } from "@/presentation/components/Msg";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { ExamResult } from "@/presentation/components/exam/ExamResult";
import { LoginForm } from "@/presentation/components/LoginForm";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { readGuestId } from "@/infrastructure/auth/guestKey";
import { getAttemptResult } from "@/infrastructure/di/examSetContainer";
import { requestLoginCodeAction, verifyLoginCodeAction } from "@/app/actions/auth";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("result");
  return { title: t("title"), robots: { index: false } };
}

export default async function ResultPage({
  params,
  searchParams,
}: {
  params: Promise<{ attemptId: string }>;
  searchParams: Promise<{ left?: string; late?: string }>;
}) {
  const { attemptId } = await params;
  // 考試中離開、回來時用暫存答案交的卷（#285 AC-3）；late＝超過期限才回來，記成白卷（#293）
  // late＝考試頁交卷時已超過期限，記成白卷（#293）
  const { left, late } = await searchParams;
  const leftNotice =
    left === "1"
      ? "result.leftExam"
      : left === "late"
        ? "result.leftExamLate"
        : late === "1"
          ? "result.submittedLate"
          : null;
  const actor = await getCurrentAccount();
  const guestId = actor ? null : await readGuestId();
  const result = await getAttemptResult().execute({ actor, guestId, attemptId });

  return (
    <Page>
      <DocumentTitle id="result.title" />
      <PageHeader title={<Msg id="result.title" />} />
      {result && leftNotice && (
        <Alert className="mb-6">
          <Msg id={leftNotice} values={{ minutes: EXAM_GRACE_SECONDS / 60 }} />
        </Alert>
      )}
      {!result && (
        <p>
          <Msg id="result.notFound" />
        </p>
      )}
      {result && !result.answerKeyVisible && (
        <section className="mb-8 rounded-xl border border-primary/40 bg-surface p-5">
          <h2 className="font-semibold">
            <Msg id="result.signupTitle" />
          </h2>
          <p className="mt-1 mb-4 text-sm text-muted-foreground">
            <Msg id="result.signupBody" />
          </p>
          <LoginForm
            requestCode={requestLoginCodeAction}
            verifyCode={verifyLoginCodeAction}
            submitLabelId="result.sendSignupCode"
          />
        </section>
      )}
      {result && <ExamResult result={result} />}
    </Page>
  );
}
