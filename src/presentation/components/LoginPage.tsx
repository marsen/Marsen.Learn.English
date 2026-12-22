"use client";

import { useTranslations } from "next-intl";
import { CardPage } from "./ui/Page";
import { LanguageSwitcher } from "./LanguageSwitcher";
import { Brand } from "./shell/TopBar";
import { LoginForm, type GoogleLogin } from "./LoginForm";
import type { LoginFormState, VerifyCodeFormState } from "./formStates";

type Props = {
  requestCode: (prev: LoginFormState, formData: FormData) => Promise<LoginFormState>;
  verifyCode: (
    prev: VerifyCodeFormState,
    formData: FormData,
  ) => Promise<VerifyCodeFormState>;
  /** 登入後要回去的站內路徑（頁面驗過才傳進來；伺服器端送出時會再驗一次） */
  redirectTo?: string;
  google?: GoogleLogin;
};

/** 登入頁的內容（文字在瀏覽器產生，切換語言時跟著變） */
export function LoginPage({ requestCode, verifyCode, redirectTo, google }: Props) {
  const t = useTranslations("login");
  return (
    <CardPage
      title={t("title")}
      description={t(google ? "descriptionWithGoogle" : "description")}
      corner={<LanguageSwitcher />}
      brand={<Brand href="/" />}
      back={{ href: "/", label: t("backHome") }}
    >
      <LoginForm
        requestCode={requestCode}
        verifyCode={verifyCode}
        redirectTo={redirectTo}
        google={google}
      />
    </CardPage>
  );
}
