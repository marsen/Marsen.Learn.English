import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { LoginError } from "@/application/auth/authResult";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { LoginPage as LoginPageContent } from "@/presentation/components/LoginPage";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { safeRedirectPath } from "@/domain/auth/safeRedirect";
import { requestLoginCodeAction, verifyLoginCodeAction } from "@/app/actions/auth";
import { googleStart } from "@/app/lib/googleStart";
import { localePath } from "@/infrastructure/i18n/localePath";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations();
  return { title: t("login.title"), robots: { index: false } };
}

/** Google 登入沒成功時 callback 帶回來的代碼；網址誰都能改，不認得的一律忽略 */
function googleErrorOf(code: unknown): LoginError | undefined {
  return code === "googleFailed" || code === "googleEmailUnverified"
    ? { code }
    : undefined;
}

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ redirect?: string | string[]; error?: string | string[] }>;
}) {
  // 登入後要回去的頁面：只收站內路徑，不合格就當沒帶（登入後走預設去處）
  const query = await searchParams;
  const back = safeRedirectPath(query.redirect) ?? undefined;
  // 已經登入就不用再登入，直接去原本要去的頁面（沒有就進總覽）
  if (await getCurrentAccount()) redirect(await localePath(back ?? "/admin"));
  const start = await googleStart();
  return (
    <>
      <DocumentTitle id="login.title" />
      <LoginPageContent
        requestCode={requestLoginCodeAction}
        verifyCode={verifyLoginCodeAction}
        redirectTo={back}
        google={start && { start, error: googleErrorOf(query.error) }}
      />
    </>
  );
}
