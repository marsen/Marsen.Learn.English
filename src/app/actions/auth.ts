"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { normalizeEmail } from "@/domain/auth/email";
import type {
  LoginFormState,
  VerifyCodeFormState,
} from "@/presentation/components/formStates";
import { SESSION_COOKIE } from "@/infrastructure/auth/session";
import {
  devLoginCodeFor,
  requestLoginCode,
  verifyLoginCode,
} from "@/infrastructure/di/authContainer";
import { readGuestId } from "@/infrastructure/auth/guestKey";
import { clientIpHash } from "@/infrastructure/auth/clientIp";
import { completeLogin } from "@/app/lib/completeLogin";
import { loginRequestState } from "@/app/lib/loginRequestState";
import { localePath } from "@/infrastructure/i18n/localePath";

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

  // 設 session、記邀請、認領路人作答、選去處；路徑再加上登入頁的語言（本來帶別的語言也換掉，#360）
  redirect(
    await localePath(
      await completeLogin({ login: result, redirectTo: formData.get("redirect") }),
    ),
  );
}

export async function logoutAction() {
  (await cookies()).delete(SESSION_COOKIE);
  redirect(await localePath("/login"));
}
