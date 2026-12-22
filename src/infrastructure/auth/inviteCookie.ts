import { cookies } from "next/headers";
import { env } from "@/infrastructure/config/env";

/**
 * 打開邀請連結後記住邀請碼的 cookie（#354）：值就是碼（公開識別，不是憑證），用的時候伺服器一律重查。
 * 14 天內註冊都算；再打開別條就蓋掉。登入成功就用掉（takeInviteCode），共用電腦的下一個人不會被算進去。
 */
const INVITE_COOKIE = "invite_code";
const FOURTEEN_DAYS = 60 * 60 * 24 * 14;

/** 只能在 Route Handler、Server Action 裡用 */
export async function setInviteCookie(code: string): Promise<void> {
  (await cookies()).set(INVITE_COOKIE, code, {
    httpOnly: true,
    secure: env.isProduction,
    sameSite: "lax",
    path: "/",
    maxAge: FOURTEEN_DAYS,
  });
}

/** 只能在 Route Handler、Server Action 裡用 */
export async function clearInviteCookie(): Promise<void> {
  (await cookies()).delete(INVITE_COOKIE);
}

/** cookie 裡的碼（沒驗過）；沒有回 null */
export async function readInviteCode(): Promise<string | null> {
  return (await cookies()).get(INVITE_COOKIE)?.value ?? null;
}

/** 讀完就刪（登入成功時用）；只能在 Route Handler、Server Action 裡用 */
export async function takeInviteCode(): Promise<string | null> {
  const code = await readInviteCode();
  if (code !== null) await clearInviteCookie();
  return code;
}
