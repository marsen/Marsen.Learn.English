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
import { notFound, redirect } from "next/navigation";
import {
  getAttemptResult,
  settleAttemptOnView,
} from "@/infrastructure/di/examSetContainer";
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
  // left＝考試中離開、回來時用暫存答案交的卷（#285 AC-3）；left=late＝超過期限才回來，記成白卷（#293）
  // late＝考試頁交卷時已超過期限，記成白卷（#293）
  const { left, late } = await searchParams;
  const actor = await getCurrentAccount();
  const guestId = actor ? null : await readGuestId();
  // 自己還沒交卷的作答（例如路人中途離開後登入，#344）：過期當場結算成白卷；期限內回考試頁用暫存交卷
  const landing = await settleAttemptOnView().execute({ actor, guestId, attemptId });
  if (landing.kind === "notFound") notFound();
  if (landing.kind === "resume") redirect(`/exam/${landing.setId}`);
  const result = await getAttemptResult().execute({ actor, guestId, attemptId });
  // 不存在、不是你的：共用錯誤頁（#335），兩者回應一致
  if (!result) notFound();
  const leftNotice =
    left === "1"
      ? "result.leftExam"
      : left === "late" || landing.late
        ? "result.leftExamLate"
        : late === "1"
          ? "result.submittedLate"
          : null;

  return (
    <Page>
      <DocumentTitle id="result.title" />
      <PageHeader title={<Msg id="result.title" />} />
      {leftNotice && (
        <Alert className="mb-6">
          <Msg id={leftNotice} values={{ minutes: EXAM_GRACE_SECONDS / 60 }} />
        </Alert>
      )}
      {!result.answerKeyVisible && (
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
      <ExamResult result={result} />
    </Page>
  );
}
