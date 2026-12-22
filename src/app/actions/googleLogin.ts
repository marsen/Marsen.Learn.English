"use server";

import { redirect } from "next/navigation";
import { safeRedirectPath } from "@/domain/auth/safeRedirect";
import { beginGoogleLogin } from "@/infrastructure/auth/googleLoginFlow";
import { googleLogin } from "@/infrastructure/di/authContainer";
import { currentLocale, localePath } from "@/infrastructure/i18n/localePath";

/**
 * 「用 Google 繼續」：記下這次登入（一次性 cookie），把使用者導去 Google 選帳號。
 * 回來由 app/auth/google/callback/route.ts 接。
 */
export async function startGoogleLoginAction(formData: FormData): Promise<void> {
  const google = googleLogin();
  // 頁面開著的時候金鑰被拿掉：按鈕還在，但不能用了
  if (!google) redirect(await localePath("/login?error=googleFailed"));
  const started = await beginGoogleLogin({
    redirectTo: safeRedirectPath(formData.get("redirect")),
    locale: await currentLocale(),
  });
  // eslint-disable-next-line no-restricted-syntax -- 站外網址（Google），不帶語言
  redirect(google.provider.authorizationUrl(started));
}
