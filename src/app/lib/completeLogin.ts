import { cookies } from "next/headers";
import { safeRedirectPath } from "@/domain/auth/safeRedirect";
import { can } from "@/domain/account/permission";
import { env } from "@/infrastructure/config/env";
import { readGuestId } from "@/infrastructure/auth/guestKey";
import { takeInviteCode } from "@/infrastructure/auth/inviteCookie";
import { SESSION_COOKIE, createSessionToken } from "@/infrastructure/auth/session";
import { getAccountRepository } from "@/infrastructure/di/authContainer";
import {
  claimGuestAttempts,
  settleOverdueAttempts,
} from "@/infrastructure/di/examSetContainer";
import { recordInvitation } from "@/infrastructure/di/inviteContainer";

const SEVEN_DAYS = 60 * 60 * 24 * 7;

/**
 * 登入成功之後要做的事，登入碼和 Google 都走這裡（#386）：設 session → 用掉邀請 cookie、記邀請 → 認領路人作答 → 結算 → 選去處。
 * 回傳站內路徑，可能不帶語言；導向由呼叫端做（語言的來源不同）。
 * 會寫 cookie，只能在 Server Action、Route Handler 用。
 */
export async function completeLogin({
  login,
  redirectTo,
}: {
  login: {
    accountId: string;
    isNew: boolean;
    /** 申請登入碼時的瀏覽器；Google 登入沒有 */
    guestId: string | null;
  };
  /** 原本要去的頁面；不用先驗，這裡會驗 */
  redirectTo: unknown;
}): Promise<string> {
  const { accountId } = login;
  const session = await createSessionToken(accountId);
  (await cookies()).set(SESSION_COOKIE, session, {
    httpOnly: true,
    secure: env.isProduction,
    sameSite: "lax",
    path: "/",
    maxAge: SEVEN_DAYS,
  });

  // 邀請（#354）：誰登入成功都先把 cookie 用掉，再記（新帳號才記；失敗在 use case 裡隔離，不影響登入）
  const inviteCode = await takeInviteCode();
  await recordInvitation().execute({ accountId, isNew: login.isNew, code: inviteCode });

  // 路人註冊／登入：把路人作答移到帳號名下，直接帶去看最近一次的完整結果（含正解）。
  // 兩個來源都認領：申請登入碼時的瀏覽器，以及現在登入的這個瀏覽器（通常是同一個）。
  const claimed = await claimGuestAttempts().execute({
    accountId,
    guestIds: [login.guestId, await readGuestId()],
  });
  // 登入是結算時機（#344，規則同 #293）：認領過來的作答過期沒交的，結算成白卷
  if (claimed.length > 0)
    await settleOverdueAttempts().execute({ accountId, guestId: null });
  // 有原本要去的頁面（站內路徑、伺服器端驗過）就回去，優先於認領後的結果頁；認領、結算照做。
  const back = safeRedirectPath(redirectTo);
  if (back) return back;
  // 最近一次認領的作答：成績頁會處理還沒交卷的（期限內回考試頁用暫存交卷）
  if (claimed.length > 0) return `/exam/result/${claimed[0]}`;

  const account = await getAccountRepository().findById(accountId);
  const backOffice =
    account &&
    (can(account.roles, "uploadSets") ||
      can(account.roles, "reviewSets") ||
      can(account.roles, "manageRoles"));
  return backOffice ? "/admin" : "/exam";
}
