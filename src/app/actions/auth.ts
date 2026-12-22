"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { normalizeEmail } from "@/domain/auth/email";
import { safeRedirectPath } from "@/domain/auth/safeRedirect";
import type {
  LoginFormState,
  VerifyCodeFormState,
} from "@/presentation/components/formStates";
import { SESSION_COOKIE, createSessionToken } from "@/infrastructure/auth/session";
import {
  devLoginCodeFor,
  requestLoginCode,
  verifyLoginCode,
} from "@/infrastructure/di/authContainer";
import { env } from "@/infrastructure/config/env";
import { readGuestId } from "@/infrastructure/auth/guestKey";
import { takeInviteCode } from "@/infrastructure/auth/inviteCookie";
import { clientIpHash } from "@/infrastructure/auth/clientIp";
import {
  claimGuestAttempts,
  settleOverdueAttempts,
} from "@/infrastructure/di/examSetContainer";
import { getAccountRepository } from "@/infrastructure/di/authContainer";
import { recordInvitation } from "@/infrastructure/di/inviteContainer";
import { can } from "@/domain/account/permission";
import { loginRequestState } from "@/app/lib/loginRequestState";
import { localePath } from "@/infrastructure/i18n/localePath";

const SEVEN_DAYS = 60 * 60 * 24 * 7;

export async function requestLoginCodeAction(
  prev: LoginFormState,
  formData: FormData,
): Promise<LoginFormState> {
  const email = normalizeEmail(String(formData.get("email") ?? ""));
  const result = await requestLoginCode().execute({
    email,
    // 記下申請的瀏覽器：登入後把路人作答移到帳號名下
    guestId: await readGuestId(),
    ipHash: await clientIpHash(),
  });
  return loginRequestState({
    prev,
    email,
    result,
    devCode: devLoginCodeFor(email),
    now: Date.now(),
  });
}

export async function verifyLoginCodeAction(
  _prev: VerifyCodeFormState,
  formData: FormData,
): Promise<VerifyCodeFormState> {
  const result = await verifyLoginCode().execute({
    email: String(formData.get("email") ?? ""),
    code: String(formData.get("code") ?? ""),
  });
  if (!result.ok) return { error: result.error };

  const session = await createSessionToken(result.accountId);
  (await cookies()).set(SESSION_COOKIE, session, {
    httpOnly: true,
    secure: env.isProduction,
    sameSite: "lax",
    path: "/",
    maxAge: SEVEN_DAYS,
  });

  // 邀請（#354）：誰登入成功都先把 cookie 用掉，再記（新帳號才記；失敗在 use case 裡隔離，不影響登入）
  const inviteCode = await takeInviteCode();
  await recordInvitation().execute({
    accountId: result.accountId,
    isNew: result.isNew,
    code: inviteCode,
  });

  // 路人註冊／登入：把路人作答移到帳號名下，直接帶去看最近一次的完整結果（含正解）。
  // 兩個來源都認領：申請登入碼時的瀏覽器，以及現在輸入登入碼的這個瀏覽器（通常是同一個）。
  const claimed = await claimGuestAttempts().execute({
    accountId: result.accountId,
    guestIds: [result.guestId, await readGuestId()],
  });
  // 登入是結算時機（#344，規則同 #293）：認領過來的作答過期沒交的，結算成白卷
  if (claimed.length > 0)
    await settleOverdueAttempts().execute({ accountId: result.accountId, guestId: null });
  // 有原本要去的頁面（站內路徑、伺服器端驗過）就回去，優先於認領後的結果頁；認領、結算照做。
  // 先驗再加語言（登入頁的語言；路徑本來帶別的語言也換掉，#360）
  const back = safeRedirectPath(formData.get("redirect"));
  if (back) redirect(await localePath(back));
  // 最近一次認領的作答：成績頁會處理還沒交卷的（期限內回考試頁用暫存交卷）
  if (claimed.length > 0) redirect(await localePath(`/exam/result/${claimed[0]}`));

  const account = await getAccountRepository().findById(result.accountId);
  const backOffice =
    account &&
    (can(account.roles, "uploadSets") ||
      can(account.roles, "reviewSets") ||
      can(account.roles, "manageRoles"));
  redirect(await localePath(backOffice ? "/admin" : "/exam"));
}

export async function logoutAction() {
  (await cookies()).delete(SESSION_COOKIE);
  redirect(await localePath("/login"));
}
