import { NextResponse, type NextRequest } from "next/server";
import type { LoginError } from "@/application/auth/authResult";
import { withLocale } from "@/domain/i18n/localePath";
import { env } from "@/infrastructure/config/env";
import {
  takeGoogleLogin,
  type GoogleLoginFlow,
} from "@/infrastructure/auth/googleLoginFlow";
import { knownGoogleError } from "@/infrastructure/auth/googleOidc";
import { googleLogin } from "@/infrastructure/di/authContainer";
import { completeLogin } from "@/app/lib/completeLogin";

/**
 * Google 登入導回來的網址（#386）。網址登記在 Google 的用戶端設定，不能改、不帶語言。
 * 失敗一律回登入頁（帶錯誤代碼和原本要去的頁面），不顯示錯誤頁。
 */
export async function GET(request: NextRequest) {
  const google = googleLogin();
  if (!google) return new Response("Not found", { status: 404 });

  const query = request.nextUrl.searchParams;
  // 這一步就把 cookie 用掉：重整、上一頁再送一次都不會再登入
  const flow = await takeGoogleLogin(query.get("state"));
  if (!flow) {
    console.error(
      "[googleLogin] 階段=state 沒有對應的登入（逾時、重整或不是這個瀏覽器）",
    );
    return toLogin(null, "googleFailed");
  }

  const error = query.get("error");
  // 使用者自己按取消：回登入頁就好，不用說失敗
  if (error === "access_denied") return toLogin(flow);
  const code = query.get("code");
  if (error || !code) {
    console.error(`[googleLogin] 階段=authorize error=${knownGoogleError(error)}`);
    return toLogin(flow, "googleFailed");
  }

  const result = await google.login.execute({
    code,
    codeVerifier: flow.verifier,
    nonce: flow.nonce,
  });
  if (!result.ok) return toLogin(flow, result.error.code);
  const path = await completeLogin({ login: result, redirectTo: flow.redirectTo });
  return seeOther(withLocale(path, flow.locale));
}

/** 回登入頁；沒有 flow 就不知道語言和去處，網址不帶語言，由 proxy 補 */
function toLogin(flow: GoogleLoginFlow | null, error?: LoginError["code"]) {
  const query = new URLSearchParams();
  if (error) query.set("error", error);
  if (flow?.redirectTo) query.set("redirect", flow.redirectTo);
  const path = query.size > 0 ? `/login?${query}` : "/login";
  return seeOther(flow ? withLocale(path, flow.locale) : path);
}

/** 主機一律用 SITE_URL，不看請求的 Host；網址上有 code，不留快取、不經 Referer 帶出去 */
function seeOther(path: string) {
  const response = NextResponse.redirect(new URL(path, env.siteUrl), 303);
  response.headers.set("Cache-Control", "no-store");
  response.headers.set("Referrer-Policy", "no-referrer");
  return response;
}
