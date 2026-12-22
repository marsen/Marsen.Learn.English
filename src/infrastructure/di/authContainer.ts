import type { AccountRepository } from "@/domain/account/accountRepository";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import type { LoginTokenRepository } from "@/domain/auth/loginTokenRepository";
import type { GoogleIdentityProvider, LoginMailer } from "@/application/auth/ports";
import {
  AddAccount,
  ListAccounts,
  SetAccountRoles,
} from "@/application/account/manageAccounts";
import { LoginWithGoogle } from "@/application/auth/loginWithGoogle";
import { SignInByEmail } from "@/application/auth/signInByEmail";
import { RequestLoginCode } from "@/application/auth/requestLoginCode";
import { VerifyLoginCode } from "@/application/auth/verifyLoginCode";
import { env } from "@/infrastructure/config/env";
import { CryptoSecretTokens } from "@/infrastructure/auth/cryptoSecretTokens";
import { GOOGLE_ENDPOINTS, GoogleOidc } from "@/infrastructure/auth/googleOidc";
import { DevMailer } from "@/infrastructure/mail/devMailer";
import { ResendMailer } from "@/infrastructure/mail/resendMailer";
import { DrizzleAccountRepository } from "@/infrastructure/persistence/drizzleAccountRepository";
import { DrizzleHoldingRepository } from "@/infrastructure/persistence/drizzleHoldingRepository";
import { DrizzleLoginTokenRepository } from "@/infrastructure/persistence/drizzleLoginTokenRepository";

/**
 * Composition Root（登入／帳號）。
 * - 資料一律存在資料庫（Drizzle + Neon），本機也一樣；沒有 DATABASE_URL 在 env 驗證時就啟動失敗。
 * - 有 RESEND_API_KEY → 真的寄信；沒有且非正式環境 → DevMailer（登入碼顯示在登入頁）。
 * 物件放在模組裡，改程式熱更新時跟著換新。
 */
type Container = {
  accounts: AccountRepository;
  tokens: LoginTokenRepository;
  holdings: HoldingRepository;
  mailer: LoginMailer;
};

function buildMailer(): LoginMailer {
  if (env.resendApiKey) {
    if (!env.mailFrom) throw new Error("[env] 設了 RESEND_API_KEY 也要設 MAIL_FROM");
    return new ResendMailer(env.resendApiKey, env.mailFrom);
  }
  if (env.isProduction) throw new Error("[env] 正式環境必須設定 RESEND_API_KEY");
  return new DevMailer();
}

let built: Container | undefined;

function container(): Container {
  return (built ??= {
    accounts: new DrizzleAccountRepository(),
    tokens: new DrizzleLoginTokenRepository(),
    holdings: new DrizzleHoldingRepository(),
    mailer: buildMailer(),
  });
}

const secrets = new CryptoSecretTokens();

export function getAccountRepository(): AccountRepository {
  return container().accounts;
}

export function requestLoginCode(): RequestLoginCode {
  const c = container();
  return new RequestLoginCode(
    c.accounts,
    c.tokens,
    secrets,
    c.mailer,
    env.loginSendLimits,
  );
}

export function verifyLoginCode(): VerifyLoginCode {
  const c = container();
  return new VerifyLoginCode(c.accounts, c.tokens, secrets);
}

let google: GoogleOidc | undefined;

/** Google 登入（#386）；沒設金鑰回 null */
export function googleLogin(): {
  provider: GoogleIdentityProvider;
  login: LoginWithGoogle;
} | null {
  if (!env.googleLogin) return null;
  // 只建一次：裡面快取 Google 的公鑰。跳轉網址固定用 SITE_URL，不看請求的 Host
  google ??= new GoogleOidc({
    ...env.googleLogin,
    redirectUri: new URL("/auth/google/callback", env.siteUrl).href,
    endpoints: GOOGLE_ENDPOINTS,
  });
  return {
    provider: google,
    login: new LoginWithGoogle(google, new SignInByEmail(container().accounts)),
  };
}

/** 開發用：取得剛「寄出」的登入碼；有真的寄信服務時一律回 null */
export function devLoginCodeFor(email: string): string | null {
  const mailer = container().mailer;
  return mailer instanceof DevMailer ? mailer.lastCodeFor(email) : null;
}

export function listAccounts(): ListAccounts {
  const c = container();
  return new ListAccounts(c.accounts, c.holdings);
}

export function addAccount(): AddAccount {
  return new AddAccount(container().accounts);
}

export function setAccountRoles(): SetAccountRoles {
  return new SetAccountRoles(container().accounts);
}
