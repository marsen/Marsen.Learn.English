import type { Metadata } from "next";
import { EXAM_GRACE_SECONDS } from "@/domain/exam/attempt";
import { getTranslations } from "next-intl/server";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { Alert } from "@/presentation/components/ui/Alert";
import { Msg } from "@/presentation/components/Msg";
import { RichMsg } from "@/presentation/components/RichMsg";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { ExamResult } from "@/presentation/components/exam/ExamResult";
import {
  ResultNextSteps,
  ResultSignup,
} from "@/presentation/components/exam/ResultNextSteps";
import { nextStepsFor, wrongCount } from "@/presentation/lib/resultView";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { readGuestId } from "@/infrastructure/auth/guestKey";
import { notFound, redirect } from "next/navigation";
import {
  getAttemptResult,
  openExam,
  perfectGrantNotice,
  settleAttemptOnView,
} from "@/infrastructure/di/examSetContainer";
import { requestLoginCodeAction, verifyLoginCodeAction } from "@/app/actions/auth";
import { googleStart } from "@/app/lib/googleStart";
import { localePath } from "@/infrastructure/i18n/localePath";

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
  if (landing.kind === "resume") redirect(await localePath(`/exam/${landing.setId}`));
  // 第一次交完整考卷就全對送 1 份（#381）：發放只在交卷那一刻，這裡只看那次有沒有送，不補送
  const reward = await perfectGrantNotice().execute({ actor, attemptId });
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
  // 看不到正解的（路人、沒有角色的帳號）當路人：註冊框、不給再考一次
  const guest = !result.answerKeyVisible;
  // 再考一次：伺服器確認這張現在還考得到才放（題組可能已下架、刪除）
  // 會員才會用到，不帶 guestId；canStart＝能開新的一場（#345：下架、刪除後只剩續交）
  const opened = guest
    ? null
    : await openExam().execute({ actor, guestId: null, setId: result.setId });
  const canRetake = !!opened && opened.ok && opened.canStart;
  // 註冊框的「用 Google 繼續」（路人才有註冊框）
  const start = guest ? await googleStart() : undefined;
  const google = start && { start };
  const steps = nextStepsFor({ guest, canRetake });

  return (
    <Page>
      <DocumentTitle id="result.title" />
      <PageHeader title={<Msg id="result.title" />} />
      {leftNotice && (
        <Alert className="mb-6">
          <Msg id={leftNotice} values={{ minutes: EXAM_GRACE_SECONDS / 60 }} />
        </Alert>
      )}
      {reward.granted && (
        <Alert className="mb-6">
          <RichMsg id="result.perfectGrant" />
        </Alert>
      )}
      {guest && (
        <div className="mb-8">
          <ResultSignup
            attemptId={result.attemptId}
            requestCode={requestLoginCodeAction}
            verifyCode={verifyLoginCodeAction}
            google={google}
          />
        </div>
      )}
      <ExamResult result={result} guest={guest} />
      <ResultNextSteps
        steps={steps}
        setId={result.setId}
        attemptId={result.attemptId}
        wrong={wrongCount(result.results)}
        requestCode={requestLoginCodeAction}
        verifyCode={verifyLoginCodeAction}
        google={google}
      />
    </Page>
  );
}
