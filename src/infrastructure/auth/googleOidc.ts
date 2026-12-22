import { createHash } from "node:crypto";
import { createRemoteJWKSet, errors, jwtVerify } from "jose";
import { z } from "zod";
import type { GoogleIdentityProvider } from "@/application/auth/ports";

/**
 * 用 Google 登入（#386）：OIDC 授權碼流程＋PKCE，用 jose 自己驗 id_token。
 * 只要 email：scope 只有 openid、email，不留 access_token。
 * log 只寫失敗階段、HTTP 狀態、認得的錯誤代碼；不寫 code、token、email、Google 回應原文。
 */
export type GoogleEndpoints = { authorize: string; token: string; jwks: string };

/** 正式的 Google 端點；寫死在程式裡，不能用環境變數改（只有測試傳假的） */
export const GOOGLE_ENDPOINTS: GoogleEndpoints = {
  authorize: "https://accounts.google.com/o/oauth2/v2/auth",
  token: "https://oauth2.googleapis.com/token",
  jwks: "https://www.googleapis.com/oauth2/v3/certs",
};

const ISSUERS = ["https://accounts.google.com", "accounts.google.com"];
const TOKEN_TIMEOUT_MS = 5000;

/** 認得、可以寫進 log 的錯誤代碼（OAuth 標準＋Google 的）；其他一律寫 unknown，不把外來文字寫進 log */
const KNOWN_ERRORS = new Set([
  "access_denied",
  "admin_policy_enforced",
  "deleted_client",
  "disabled_client",
  "disallowed_useragent",
  "invalid_client",
  "invalid_grant",
  "invalid_request",
  "invalid_scope",
  "org_internal",
  "redirect_uri_mismatch",
  "server_error",
  "temporarily_unavailable",
  "unauthorized_client",
  "unsupported_grant_type",
  "unsupported_response_type",
]);

export function knownGoogleError(error: unknown): string {
  return typeof error === "string" && KNOWN_ERRORS.has(error) ? error : "unknown";
}

const tokenResponse = z.object({ id_token: z.string().min(1) });
const errorResponse = z.object({ error: z.string() });

type Options = {
  clientId: string;
  clientSecret: string;
  redirectUri: string;
  endpoints: GoogleEndpoints;
  /** 等 Google 換 token 最多幾毫秒（測試用短的） */
  timeoutMs?: number;
};

export class GoogleOidc implements GoogleIdentityProvider {
  /** 公鑰由 jose 快取，所以整個網站共用一個 GoogleOidc */
  private readonly keys: ReturnType<typeof createRemoteJWKSet>;

  constructor(private readonly options: Options) {
    this.keys = createRemoteJWKSet(new URL(options.endpoints.jwks));
  }

  authorizationUrl(input: {
    state: string;
    nonce: string;
    codeChallenge: string;
  }): string {
    const url = new URL(this.options.endpoints.authorize);
    url.search = new URLSearchParams({
      client_id: this.options.clientId,
      redirect_uri: this.options.redirectUri,
      response_type: "code",
      scope: "openid email",
      state: input.state,
      nonce: input.nonce,
      code_challenge: input.codeChallenge,
      code_challenge_method: "S256",
      prompt: "select_account",
    }).toString();
    return url.href;
  }

  async exchange(input: {
    code: string;
    codeVerifier: string;
    nonce: string;
  }): Promise<{ ok: true; email: string; emailVerified: boolean } | { ok: false }> {
    const idToken = await this.requestIdToken(input.code, input.codeVerifier);
    if (!idToken) return { ok: false };
    const claims = await this.verifyIdToken(idToken, input.nonce);
    if (!claims) return { ok: false };
    return {
      ok: true,
      email: claims.email,
      // Google 文件裡布林和字串都出現過；其他值（含沒有）一律當沒驗證
      emailVerified: claims.emailVerified === true || claims.emailVerified === "true",
    };
  }

  private async requestIdToken(
    code: string,
    codeVerifier: string,
  ): Promise<string | null> {
    let status: number | undefined;
    let body: unknown;
    try {
      const response = await fetch(this.options.endpoints.token, {
        method: "POST",
        headers: { accept: "application/json" },
        body: new URLSearchParams({
          grant_type: "authorization_code",
          code,
          code_verifier: codeVerifier,
          client_id: this.options.clientId,
          client_secret: this.options.clientSecret,
          redirect_uri: this.options.redirectUri,
        }),
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(this.options.timeoutMs ?? TOKEN_TIMEOUT_MS),
      });
      status = response.status;
      body = await response.json();
    } catch (error) {
      if (!isFetchFailure(error)) throw error;
      console.error(`[googleLogin] 階段=token HTTP ${status ?? "-"} ${error.name}`);
      return null;
    }
    const token = tokenResponse.safeParse(body);
    if (status === 200 && token.success) return token.data.id_token;
    const failure = errorResponse.safeParse(body);
    const reason = knownGoogleError(failure.data?.error);
    console.error(`[googleLogin] 階段=token HTTP ${status} error=${reason}`);
    return null;
  }

  private async verifyIdToken(idToken: string, nonce: string) {
    const { clientId } = this.options;
    let payload;
    try {
      ({ payload } = await jwtVerify(idToken, this.keys, {
        issuer: ISSUERS,
        audience: clientId,
        algorithms: ["RS256"],
        // 沒有列的話，缺 exp 的 token 會過
        requiredClaims: ["exp", "iat", "sub", "email", "nonce"],
        // 沒設的話，iat 在未來的 token 會過
        maxTokenAge: "10m",
        clockTolerance: 30,
      }));
    } catch (error) {
      // JOSEError：驗證沒過、公鑰拿不到或逾時；TypeError：公鑰的伺服器連不上
      if (error instanceof errors.JOSEError)
        console.error(`[googleLogin] 階段=idToken ${error.code}`);
      else if (error instanceof TypeError)
        console.error("[googleLogin] 階段=idToken 拿不到公鑰");
      else throw error;
      return null;
    }
    const wrongParty = payload.azp !== undefined && payload.azp !== clientId;
    if (payload.nonce !== nonce || wrongParty || typeof payload.email !== "string") {
      console.error("[googleLogin] 階段=idToken nonce、azp 或 email 不對");
      return null;
    }
    return { email: payload.email, emailVerified: payload.email_verified };
  }
}

/** fetch 已知的失敗：連不上或被導走（TypeError）、逾時（TimeoutError）、回的不是 JSON（SyntaxError） */
function isFetchFailure(error: unknown): error is Error {
  return (
    error instanceof TypeError ||
    error instanceof SyntaxError ||
    (error instanceof DOMException && error.name === "TimeoutError")
  );
}

/** PKCE S256：網址上帶 verifier 的雜湊，換 token 時才拿出 verifier */
export function codeChallengeOf(codeVerifier: string): string {
  return createHash("sha256").update(codeVerifier).digest("base64url");
}
