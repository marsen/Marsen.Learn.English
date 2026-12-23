"use client";

import { useActionState, useEffect, useId, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import type { LoginFormState, VerifyCodeFormState } from "./formStates";
import { Alert } from "./ui/Alert";
import { Button } from "./ui/Button";
import { GoogleLogo } from "./GoogleLogo";
import { CodeInput } from "./CodeInput";
import { PrivacyLink } from "./PrivacyLink";
import { LOGIN_CODE_LENGTH, LOGIN_TOKEN_TTL_MINUTES } from "@/domain/auth/loginToken";
import type { LoginError } from "@/application/auth/authResult";
import { loginErrorText } from "@/presentation/lib/errorMessages";

type RequestAction = (
  prev: LoginFormState,
  formData: FormData,
) => Promise<LoginFormState>;
type VerifyAction = (
  prev: VerifyCodeFormState,
  formData: FormData,
) => Promise<VerifyCodeFormState>;

/** 「用 Google 繼續」（#386）；沒設金鑰、在 App 內建瀏覽器裡就沒有 */
export type GoogleLogin = {
  /** 按下去：導去 Google */
  start: (formData: FormData) => Promise<void>;
  /** 從 Google 回來但沒登入成功的原因 */
  error?: LoginError;
};

type Props = {
  requestCode: RequestAction;
  verifyCode: VerifyAction;
  /** 第一步按鈕文字的翻譯 key；沒給就用 login.sendCode（寄登入碼） */
  submitLabelId?: string;
  /** 登入後要回去的站內路徑；跟登入碼一起送到伺服器，伺服器端再驗一次 */
  redirectTo?: string;
  google?: GoogleLogin;
};

// 手機輸入框高一點（48px）好點；電腦照舊
const field =
  "w-full rounded-lg border border-border bg-surface px-3 py-3 text-base md:py-2";
// 「重寄」「換 email」：電腦是小字連結；手機加高到 44px，手指好點
const textAction =
  "text-primary underline disabled:opacity-60 max-md:inline-flex max-md:min-h-11 max-md:items-center";

/**
 * 登入／註冊：兩步驟。
 * 1. 用 Google 繼續（有的話，直接登入，沒有第 2 步），或輸入 email → 寄一組 6 位數登入碼
 * 2. 在同一個畫面輸入登入碼 → 登入（第一次用的 email 會自動建立帳號）
 */
export function LoginForm({
  requestCode,
  verifyCode,
  submitLabelId,
  redirectTo,
  google,
}: Props) {
  const t = useTranslations();
  // 同一頁可能有兩個表單（成績頁上下各一個註冊框，#353）：id 不能撞
  const emailId = `${useId()}email`;
  const [sent, requestAction, requesting] = useActionState(requestCode, {});
  // 寄出後想換 email：回到第一步；寄出新的一組就回到第二步
  const [changingEmail, setChangingEmail] = useState(false);
  const [lastSentAt, setLastSentAt] = useState<number | undefined>();
  if (sent.sentAt !== lastSentAt) {
    setLastSentAt(sent.sentAt);
    setChangingEmail(false);
  }

  if (sent.sentTo && !changingEmail) {
    return (
      <div className="grid gap-4">
        <Alert>
          {t.rich("login.sent", {
            email: sent.sentTo,
            minutes: LOGIN_TOKEN_TTL_MINUTES,
            b: (chunks) => <b>{chunks}</b>,
          })}
        </Alert>
        {sent.error && <Alert tone="error">{loginErrorText(t, sent.error)}</Alert>}
        {sent.devCode && <Alert>{t("login.devCode", { code: sent.devCode })}</Alert>}
        {/* 每寄出一組新的碼就重新開始（清掉上一組的錯誤訊息） */}
        <CodeStep
          key={sent.sentAt}
          email={sent.sentTo}
          verifyCode={verifyCode}
          redirectTo={redirectTo}
        />
        <div className="flex flex-wrap justify-center gap-x-6 gap-y-1 text-sm md:justify-start md:gap-x-4">
          <form action={requestAction}>
            <input type="hidden" name="email" value={sent.sentTo} />
            <button type="submit" disabled={requesting} className={textAction}>
              {requesting ? t("common.sending") : t("login.resend")}
            </button>
          </form>
          <button
            type="button"
            onClick={() => setChangingEmail(true)}
            className={textAction}
          >
            {t("login.changeEmail")}
          </button>
        </div>
      </div>
    );
  }

  const error = sent.error ?? google?.error;
  return (
    <div className="grid gap-4">
      {error && (
        <Alert tone="error">
          {/* email 註冊滿了還可以用 Google（不寄信，不受這個上限限制） */}
          {google && error.code === "signupsFull"
            ? t("login.signupsFullWithGoogle")
            : loginErrorText(t, error)}
        </Alert>
      )}
      {google && (
        <>
          <form action={google.start}>
            {redirectTo && <input type="hidden" name="redirect" value={redirectTo} />}
            <Button type="submit" variant="google" touch className="w-full">
              <GoogleLogo />
              {t("login.google")}
            </Button>
          </form>
          <div className="flex items-center gap-3 text-sm text-muted-foreground">
            <span aria-hidden="true" className="h-px flex-1 bg-border" />
            {t("login.or")}
            <span aria-hidden="true" className="h-px flex-1 bg-border" />
          </div>
        </>
      )}
      <form action={requestAction} className="grid gap-4">
        <div>
          <label htmlFor={emailId} className="mb-1 block font-medium">
            {t("login.email")}
          </label>
          <input
            id={emailId}
            name="email"
            type="email"
            required
            autoComplete="email"
            // 送出後 React 會把表單重設回 defaultValue：失敗時要留著剛剛輸入的 email
            defaultValue={sent.email ?? sent.sentTo}
            className={field}
          />
        </div>
        <Button
          type="submit"
          variant={google ? "secondary" : "primary"}
          touch
          disabled={requesting}
        >
          {requesting ? t("common.sending") : t(submitLabelId ?? "login.sendCode")}
        </Button>
      </form>
      <p className="text-center text-sm text-muted-foreground">
        <PrivacyLink newTab />
      </p>
    </div>
  );
}

/** 第二步：輸入登入碼（6 格，填滿自動送出；輸錯就清空重來） */
function CodeStep({
  email,
  verifyCode,
  redirectTo,
}: {
  email: string;
  verifyCode: VerifyAction;
  redirectTo?: string;
}) {
  const t = useTranslations();
  const codeId = `${useId()}code`;
  const [verified, verifyAction, verifying] = useActionState(verifyCode, {});
  // 一次只送一個：填滿自動送出的同時又按了登入／Enter，第二次會多扣一次猜錯次數
  const submitted = useRef(false);
  useEffect(() => {
    submitted.current = false;
  }, [verified]);
  // 每次送出拿到新結果就換一個 key：方格清空、游標回第一格、重新播放晃動
  const [lastResult, setLastResult] = useState(verified);
  const [round, setRound] = useState(0);
  if (verified !== lastResult) {
    setLastResult(verified);
    setRound((r) => r + 1);
  }
  return (
    <form
      action={verifyAction}
      onSubmit={(e) => {
        if (submitted.current) e.preventDefault();
        submitted.current = true;
      }}
      className="grid gap-4"
    >
      {verified.error && (
        <Alert tone="error" size="md">
          {loginErrorText(t, verified.error)}
        </Alert>
      )}
      <input type="hidden" name="email" value={email} />
      {redirectTo && <input type="hidden" name="redirect" value={redirectTo} />}
      <div>
        <label htmlFor={codeId} className="mb-2 block font-medium">
          {t("login.code")}
        </label>
        <CodeInput
          key={round}
          id={codeId}
          name="code"
          length={LOGIN_CODE_LENGTH}
          invalid={Boolean(verified.error)}
          disabled={verifying}
          label={t("login.code")}
        />
      </div>
      <Button type="submit" touch disabled={verifying}>
        {verifying ? t("login.submitting") : t("login.submit")}
      </Button>
    </form>
  );
}
