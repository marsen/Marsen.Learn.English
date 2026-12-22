"use client";

import type { ComponentProps } from "react";
import { useTranslations } from "next-intl";
import { LoginForm } from "@/presentation/components/LoginForm";
import { ButtonLink } from "@/presentation/components/ui/Button";
import { resultPath, type NextStep } from "@/presentation/lib/resultView";
import { BELOW_STICKY } from "./ExamResult";

type SignupActions = Pick<
  ComponentProps<typeof LoginForm>,
  "requestCode" | "verifyCode" | "google"
>;

/**
 * 成績頁的註冊框（路人）：註冊後回到正在看的這份成績（redirectTo，伺服器端再用 safeRedirectPath 驗）。
 * 分數上面一個；頁尾一個（id="signup"，「只看錯題」的提示連過來）。
 */
export function ResultSignup({
  attemptId,
  wrong,
  id,
  ...actions
}: SignupActions & {
  attemptId: string;
  /** 有給（> 0）就講「你錯的 N 題」，沒給用一般的標題 */
  wrong?: number;
  id?: string;
}) {
  const t = useTranslations();
  return (
    <section
      id={id}
      className={`rounded-xl border border-primary/40 bg-surface p-5 ${BELOW_STICKY}`}
    >
      <h2 className="mb-4 font-semibold">
        {wrong ? t("result.signupWrongTitle", { n: wrong }) : t("result.signupTitle")}
      </h2>
      <LoginForm
        {...actions}
        submitLabelId="result.sendSignupCode"
        redirectTo={resultPath(attemptId)}
      />
    </section>
  );
}

/** 看完的下一步（#353）：要放哪些由 nextStepsFor 決定 */
export function ResultNextSteps({
  steps,
  setId,
  attemptId,
  wrong,
  ...actions
}: SignupActions & {
  steps: NextStep[];
  setId: string;
  attemptId: string;
  wrong: number;
}) {
  const t = useTranslations();
  const guest = steps.includes("signup");
  return (
    <div className="mt-10 grid gap-4">
      {guest && (
        <ResultSignup id="signup" attemptId={attemptId} wrong={wrong} {...actions} />
      )}
      <nav
        aria-label={t("result.nextSteps")}
        className="grid gap-3 sm:flex sm:flex-wrap sm:justify-center"
      >
        {steps.includes("retake") && (
          <ButtonLink href={`/exam/${encodeURIComponent(setId)}`} touch>
            {t("result.retake")}
          </ButtonLink>
        )}
        {steps.includes("history") && (
          <ButtonLink href="/exam/history" variant="secondary" touch>
            {t("nav.items.history")}
          </ButtonLink>
        )}
        {steps.includes("examList") && (
          <ButtonLink href="/exam" variant="secondary" touch>
            {t(guest ? "result.backToExamList" : "result.examList")}
          </ButtonLink>
        )}
      </nav>
    </div>
  );
}
