import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { LoginError } from "@/application/auth/authResult";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import {
  LoginPage as LoginPageContent,
  type LoginInvite,
} from "@/presentation/components/LoginPage";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { readInviteCode } from "@/infrastructure/auth/inviteCookie";
import { getTrialExam } from "@/infrastructure/di/examSetContainer";
import { resolveInvite } from "@/infrastructure/di/inviteContainer";
import { safeRedirectPath } from "@/domain/auth/safeRedirect";
import { requestLoginCodeAction, verifyLoginCodeAction } from "@/app/actions/auth";
import { googleStart } from "@/app/lib/googleStart";
import { localePath } from "@/infrastructure/i18n/localePath";

type SearchParams = Promise<{
  redirect?: string | string[];
  /** 從邀請連結來的（#354）；只影響顯示 */
  invite?: string | string[];
  /** Google 登入沒成功時 callback 帶回來的（#386） */
  error?: string | string[];
}>;

export async function generateMetadata({
  searchParams,
}: {
  searchParams: SearchParams;
}): Promise<Metadata> {
  const t = await getTranslations();
  // 貼到聊天室的預覽由對方的伺服器抓，沒有 cookie，所以只看網址
  const invited = (await searchParams).invite === "1";
  return {
    title: t(invited ? "login.invite.title" : "login.title"),
    robots: { index: false },
  };
}

/**
 * 登入頁要不要換成邀請的內容（#354）：cookie 裡的碼現在有效就換（沒帶 invite=1 也一樣，試考完回來還看得到）；
 * 從邀請連結來、但沒有有效的碼，說連結無效。查碼時出錯（unknown）不知道有沒有效，照一般登入頁，cookie 留著。
 */
async function inviteFor(fromLink: boolean): Promise<LoginInvite | undefined> {
  const code = await readInviteCode();
  const display = await resolveInvite().forDisplay(code);
  if (display === "valid") {
    const trial = await getTrialExam().execute();
    return {
      status: "valid",
      trialHref: trial ? `/exam/${encodeURIComponent(trial.setId)}` : "/exam",
    };
  }
  return fromLink && display === "invalid" ? { status: "invalid" } : undefined;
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
  searchParams: SearchParams;
}) {
  // 登入後要回去的頁面：只收站內路徑，不合格就當沒帶（登入後走預設去處）
  const query = await searchParams;
  const back = safeRedirectPath(query.redirect) ?? undefined;
  // 已經登入就不用再登入，直接去原本要去的頁面（沒有就進總覽）
  if (await getCurrentAccount()) redirect(await localePath(back ?? "/admin"));
  const start = await googleStart();
  const invite = await inviteFor(query.invite === "1");
  return (
    <>
      <DocumentTitle
        id={invite?.status === "valid" ? "login.invite.title" : "login.title"}
      />
      <LoginPageContent
        requestCode={requestLoginCodeAction}
        verifyCode={verifyLoginCodeAction}
        redirectTo={back}
        google={start && { start, error: googleErrorOf(query.error) }}
        invite={invite}
      />
    </>
  );
}
