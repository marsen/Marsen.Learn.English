import { isValidEmail, normalizeEmail } from "@/domain/auth/email";
import type { VerifyLoginCodeResult } from "./authResult";
import type { GoogleIdentityProvider } from "./ports";
import type { SignInByEmail } from "./signInByEmail";

/**
 * 用 Google 導回來的 code 完成登入（#386）：只認 Google 驗證過的 email，
 * 之後跟登入碼走同一個註冊入口（SignInByEmail）。不受每日註冊上限限制（不寄信）。
 */
export class LoginWithGoogle {
  constructor(
    private readonly google: GoogleIdentityProvider,
    private readonly signIn: SignInByEmail,
  ) {}

  async execute(input: {
    code: string;
    codeVerifier: string;
    nonce: string;
  }): Promise<VerifyLoginCodeResult> {
    const identity = await this.google.exchange(input);
    if (!identity.ok) return { ok: false, error: { code: "googleFailed" } };
    if (!identity.emailVerified)
      return { ok: false, error: { code: "googleEmailUnverified" } };
    const email = normalizeEmail(identity.email);
    if (!isValidEmail(email)) return { ok: false, error: { code: "googleFailed" } };
    return { ok: true, ...(await this.signIn.execute(email)), guestId: null };
  }
}
