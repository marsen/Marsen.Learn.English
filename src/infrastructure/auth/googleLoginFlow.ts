import { randomBytes } from "node:crypto";
import { SignJWT, errors, jwtVerify } from "jose";
import { cookies } from "next/headers";
import { z } from "zod";
import { LOCALES, type Locale } from "@/domain/i18n/locale";
import { env } from "@/infrastructure/config/env";
import { codeChallengeOf } from "./googleOidc";

/**
 * 去 Google 之前寫的一次性 cookie（#386）：回來時證明是同一個瀏覽器發起的（state），
 * 並帶著 nonce、PKCE verifier、登入後要回去的頁面和語言。
 *
 * 內容是 HS256 簽過的 JWT，跟 session 用同一把 AUTH_SECRET，所以兩種不能互相代替：
 * 這裡有 aud、絕對不放 sub（session 只看 sub），驗的時候要求 aud。
 */
const secret = new TextEncoder().encode(env.authSecret);
const AUDIENCE = "google-login";
const TEN_MINUTES = 60 * 10;
const COOKIE_PATH = "/auth/google/callback";
/** 瀏覽器單一 cookie 上限約 4 KB；太長的去處就不帶，登入後走預設去處 */
const MAX_REDIRECT_BYTES = 1500;
/** 32 bytes 的 base64url */
const STATE = /^[A-Za-z0-9_-]{43}$/;

const flowSchema = z.object({
  state: z.string().regex(STATE),
  nonce: z.string().min(1),
  verifier: z.string().min(1),
  redirectTo: z.string().optional(),
  locale: z.enum(LOCALES),
});
export type GoogleLoginFlow = z.infer<typeof flowSchema>;

/** 名字帶 state 的前 12 字：好幾個分頁同時登入不會互相蓋掉 */
const cookieName = (state: string) => `google_login_${state.slice(0, 12)}`;

const random = () => randomBytes(32).toString("base64url");

export async function createFlowToken(flow: GoogleLoginFlow): Promise<string> {
  return new SignJWT({ ...flow })
    .setProtectedHeader({ alg: "HS256" })
    .setAudience(AUDIENCE)
    .setIssuedAt()
    .setExpirationTime(`${TEN_MINUTES}s`)
    .sign(secret);
}

/** 不是我們簽的、過期、不是登入流程用的都回 null */
export async function verifyFlowToken(token: string): Promise<GoogleLoginFlow | null> {
  try {
    const { payload } = await jwtVerify(token, secret, {
      audience: AUDIENCE,
      algorithms: ["HS256"],
      requiredClaims: ["exp"],
    });
    return flowSchema.safeParse(payload).data ?? null;
  } catch (error) {
    if (error instanceof errors.JOSEError) return null;
    throw error;
  }
}

/** 開始登入：寫 cookie，回傳要帶去 Google 的三個值（只能在 Server Action 裡用） */
export async function beginGoogleLogin(input: {
  /** 驗過的站內路徑 */
  redirectTo: string | null;
  locale: Locale;
}): Promise<{ state: string; nonce: string; codeChallenge: string }> {
  const { redirectTo, locale } = input;
  const flow: GoogleLoginFlow = {
    state: random(),
    nonce: random(),
    verifier: random(),
    locale,
    ...(redirectTo && Buffer.byteLength(redirectTo) <= MAX_REDIRECT_BYTES
      ? { redirectTo }
      : {}),
  };
  (await cookies()).set(cookieName(flow.state), await createFlowToken(flow), {
    httpOnly: true,
    secure: env.isProduction,
    // Google 導回來是從別的網站點過來的 GET，lax 才會帶上
    sameSite: "lax",
    path: COOKIE_PATH,
    maxAge: TEN_MINUTES,
  });
  return {
    state: flow.state,
    nonce: flow.nonce,
    codeChallenge: codeChallengeOf(flow.verifier),
  };
}

/**
 * Google 導回來：用網址上的 state 找出這次登入的 cookie，用一次就刪。
 * 找不到、過期、state 不符都回 null。只刪這一個，別的分頁的不動。
 */
export async function takeGoogleLogin(
  state: string | null,
): Promise<GoogleLoginFlow | null> {
  // 先驗格式才拿去組 cookie 名字
  if (!state || !STATE.test(state)) return null;
  const store = await cookies();
  const name = cookieName(state);
  const token = store.get(name)?.value;
  if (!token) return null;
  // 刪的時候要帶一樣的 path，瀏覽器才認得是同一個
  store.delete({ name, path: COOKIE_PATH });
  const flow = await verifyFlowToken(token);
  return flow?.state === state ? flow : null;
}
