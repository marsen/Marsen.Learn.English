"use client";

import { useTranslations } from "next-intl";
import { CardPage } from "./ui/Page";
import { LanguageSwitcher } from "./LanguageSwitcher";
import { Brand } from "./shell/TopBar";
import { LocaleLink } from "./LocaleLink";
import { LoginForm, type GoogleLogin } from "./LoginForm";
import { Alert } from "./ui/Alert";
import type { LoginFormState, VerifyCodeFormState } from "./formStates";

/** 從邀請連結來的（#354）：有效就換成邀請的文字，無效只多一句說明。不帶邀請人的任何資訊 */
export type LoginInvite =
  | {
      status: "valid";
      /** 「先試考一份」連到哪：公開考卷，沒有就是考卷清單 */
      trialHref: string;
    }
  | { status: "invalid" };

type Props = {
  requestCode: (prev: LoginFormState, formData: FormData) => Promise<LoginFormState>;
  verifyCode: (
    prev: VerifyCodeFormState,
    formData: FormData,
  ) => Promise<VerifyCodeFormState>;
  /** 登入後要回去的站內路徑（頁面驗過才傳進來；伺服器端送出時會再驗一次） */
  redirectTo?: string;
  google?: GoogleLogin;
  invite?: LoginInvite;
};

/** 登入頁的內容（文字在瀏覽器產生，切換語言時跟著變） */
export function LoginPage({
  requestCode,
  verifyCode,
  redirectTo,
  google,
  invite,
}: Props) {
  const t = useTranslations("login");
  const invited = invite?.status === "valid";
  return (
    <CardPage
      title={t(invited ? "invite.title" : "title")}
      description={t(
        `${invited ? "invite." : ""}${google ? "descriptionWithGoogle" : "description"}`,
      )}
      corner={<LanguageSwitcher />}
      brand={<Brand href="/" />}
      back={{ href: "/", label: t("backHome") }}
    >
      {invite?.status === "invalid" && (
        <Alert className="mb-4">{t("invite.invalid")}</Alert>
      )}
      <LoginForm
        requestCode={requestCode}
        verifyCode={verifyCode}
        redirectTo={redirectTo}
        google={google}
      />
      {invited && (
        <div className="mt-6 text-sm text-muted-foreground">
          <p>{t("invite.member")}</p>
          <LocaleLink
            href={invite.trialHref}
            className="mt-1 inline-flex min-h-11 items-center text-primary underline"
          >
            {t("invite.trial")}
          </LocaleLink>
        </div>
      )}
    </CardPage>
  );
}
