import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { LoginPage as LoginPageContent } from "@/presentation/components/LoginPage";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { safeRedirectPath } from "@/domain/auth/safeRedirect";
import { requestLoginCodeAction, verifyLoginCodeAction } from "@/app/actions/auth";
import { localePath } from "@/infrastructure/i18n/localePath";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations();
  return { title: t("login.title"), robots: { index: false } };
}

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ redirect?: string | string[] }>;
}) {
  // 登入後要回去的頁面：只收站內路徑，不合格就當沒帶（登入後走預設去處）
  const back = safeRedirectPath((await searchParams).redirect) ?? undefined;
  // 已經登入就不用再登入，直接去原本要去的頁面（沒有就進總覽）
  if (await getCurrentAccount()) redirect(await localePath(back ?? "/admin"));
  return (
    <>
      <DocumentTitle id="login.title" />
      <LoginPageContent
        requestCode={requestLoginCodeAction}
        verifyCode={verifyLoginCodeAction}
        redirectTo={back}
      />
    </>
  );
}
