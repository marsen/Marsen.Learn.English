/**
 * application 層需要、由 infrastructure 實作的外部能力（port）。
 */

/** 寄信：登入碼，以及給管理員的通知 */
export interface LoginMailer {
  sendLoginCode(to: string, code: string): Promise<void>;
  sendAdminNotice(to: string, subject: string, text: string): Promise<void>;
}

/** 產生隨機識別、6 位數登入碼，以及雜湊 */
export interface SecretTokens {
  generate(): string;
  generateCode(): string;
  hash(token: string): string;
}

/** 用 Google 證明 email 是誰的（OIDC 授權碼流程） */
export interface GoogleIdentityProvider {
  /** 要把使用者導去 Google 的網址 */
  authorizationUrl(input: {
    state: string;
    nonce: string;
    codeChallenge: string;
  }): string;
  /** 用 Google 導回來的 code 換這個人的 email；換不到、驗證沒過都是 ok: false */
  exchange(input: {
    code: string;
    codeVerifier: string;
    nonce: string;
  }): Promise<{ ok: true; email: string; emailVerified: boolean } | { ok: false }>;
}

export type Clock = () => Date;
