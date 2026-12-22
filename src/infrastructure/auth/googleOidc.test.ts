import { createServer, type IncomingMessage, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { exportJWK, generateKeyPair, SignJWT, type JWTPayload } from "jose";
import {
  afterAll,
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";
import { codeChallengeOf, GOOGLE_ENDPOINTS, GoogleOidc } from "./googleOidc";

/**
 * 在本機起一個假的 OIDC 伺服器（token、公鑰），id_token 用真的 RS256 金鑰簽，真的走驗簽。
 * 不連外網。過期、太早這些時間都離現在很遠（一小時），不受執行快慢影響。
 */
const CLIENT_ID = "client-1.apps.googleusercontent.com";
const SECRETS = {
  clientSecret: "google-client-secret",
  code: "auth-code-1",
  codeVerifier: "verifier-1",
  nonce: "nonce-1",
  email: "someone@example.com",
};
const HOUR = 3600;

type Keys = Awaited<ReturnType<typeof generateKeyPair>>;
let good: Keys;
let other: Keys;
let server: Server;
let base: string;
let logs: string[];

/** 這次 token 端點怎麼回；"hang" 是一直不回 */
let tokenReply: { status: number; body: string; location?: string } | "hang";
let jwksStatus: number;
let tokenRequest: { form: URLSearchParams; contentType?: string } | undefined;

async function read(req: IncomingMessage) {
  let text = "";
  for await (const chunk of req) text += chunk;
  return text;
}

beforeAll(async () => {
  good = await generateKeyPair("RS256");
  other = await generateKeyPair("RS256");
  const jwk = {
    ...(await exportJWK(good.publicKey)),
    kid: "k1",
    alg: "RS256",
    use: "sig",
  };
  server = createServer(async (req, res) => {
    // 模擬連不上：什麼都不回就斷線
    if (req.url === "/down") {
      req.socket.destroy();
      return;
    }
    if (req.url === "/certs") {
      res.writeHead(jwksStatus, { "content-type": "application/json" });
      res.end(JSON.stringify({ keys: [jwk] }));
      return;
    }
    tokenRequest = {
      form: new URLSearchParams(await read(req)),
      contentType: req.headers["content-type"],
    };
    if (tokenReply === "hang") return;
    const { status, body, location } = tokenReply;
    res.writeHead(status, {
      "content-type": "application/json",
      ...(location ? { location } : {}),
    });
    res.end(body);
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  base = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
});

afterAll(async () => {
  server.closeAllConnections();
  await new Promise((resolve) => server.close(resolve));
});

beforeEach(() => {
  jwksStatus = 200;
  tokenRequest = undefined;
  logs = [];
  vi.spyOn(console, "error").mockImplementation((...args) => {
    logs.push(args.join(" "));
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  // 不管成功失敗，log 都不能有秘密
  for (const secret of Object.values(SECRETS))
    expect(logs.join("\n")).not.toContain(secret);
});

const now = () => Math.floor(Date.now() / 1000);

const claims = (over: JWTPayload = {}): JWTPayload => ({
  iss: "https://accounts.google.com",
  aud: CLIENT_ID,
  azp: CLIENT_ID,
  sub: "google-sub-1",
  email: SECRETS.email,
  email_verified: true,
  nonce: SECRETS.nonce,
  iat: now(),
  exp: now() + HOUR,
  ...over,
});

const sign = (payload: JWTPayload, key = good.privateKey) =>
  new SignJWT(payload).setProtectedHeader({ alg: "RS256", kid: "k1" }).sign(key);

const reply = (status: number, body: unknown) => {
  tokenReply = { status, body: typeof body === "string" ? body : JSON.stringify(body) };
};

const oidc = (over: { jwks?: string; token?: string; timeoutMs?: number } = {}) =>
  new GoogleOidc({
    clientId: CLIENT_ID,
    clientSecret: SECRETS.clientSecret,
    redirectUri: "http://localhost:3100/auth/google/callback",
    endpoints: {
      authorize: GOOGLE_ENDPOINTS.authorize,
      token: over.token ?? `${base}/token`,
      jwks: over.jwks ?? `${base}/certs`,
    },
    timeoutMs: over.timeoutMs,
  });

const exchange = (target = oidc()) =>
  target.exchange({
    code: SECRETS.code,
    codeVerifier: SECRETS.codeVerifier,
    nonce: SECRETS.nonce,
  });

describe("GoogleOidc.authorizationUrl", () => {
  it("應該導到 Google，只要 openid、email，帶 state、nonce、PKCE", () => {
    const url = new URL(
      oidc().authorizationUrl({ state: "s", nonce: "n", codeChallenge: "c" }),
    );
    expect(url.origin + url.pathname).toBe(
      "https://accounts.google.com/o/oauth2/v2/auth",
    );
    expect(Object.fromEntries(url.searchParams)).toEqual({
      client_id: CLIENT_ID,
      redirect_uri: "http://localhost:3100/auth/google/callback",
      response_type: "code",
      scope: "openid email",
      state: "s",
      nonce: "n",
      code_challenge: "c",
      code_challenge_method: "S256",
      prompt: "select_account",
    });
  });

  it("PKCE 應該照 RFC 7636 附錄 B 的範例算", () => {
    expect(codeChallengeOf("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk")).toBe(
      "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
    );
  });
});

describe("GoogleOidc.exchange：成功", () => {
  it("應該用表單送出 code 和 verifier，回傳驗過的 email", async () => {
    reply(200, { id_token: await sign(claims()), access_token: "unused" });
    expect(await exchange()).toEqual({
      ok: true,
      email: SECRETS.email,
      emailVerified: true,
    });
    expect(tokenRequest?.contentType).toContain("application/x-www-form-urlencoded");
    expect(Object.fromEntries(tokenRequest!.form)).toEqual({
      grant_type: "authorization_code",
      code: SECRETS.code,
      code_verifier: SECRETS.codeVerifier,
      client_id: CLIENT_ID,
      client_secret: SECRETS.clientSecret,
      redirect_uri: "http://localhost:3100/auth/google/callback",
    });
    expect(logs).toEqual([]);
  });

  it("應該也收 iss 沒有 https:// 的、沒有 azp 的", async () => {
    reply(200, {
      id_token: await sign(claims({ iss: "accounts.google.com", azp: undefined })),
    });
    expect((await exchange()).ok).toBe(true);
  });

  it.each([
    [true, true],
    ["true", true],
    [false, false],
    ["false", false],
    [1, false],
    [undefined, false],
  ])("email_verified 是 %j 時應該回 %j", async (value, expected) => {
    reply(200, { id_token: await sign(claims({ email_verified: value })) });
    expect(await exchange()).toMatchObject({ ok: true, emailVerified: expected });
  });
});

describe("GoogleOidc.exchange：id_token 驗證沒過", () => {
  it.each<[string, () => JWTPayload]>([
    ["aud 是別的網站", () => ({ aud: "someone-else" })],
    ["iss 不是 Google", () => ({ iss: "https://evil.example" })],
    ["nonce 不對", () => ({ nonce: "other" })],
    ["azp 是別的網站", () => ({ aud: [CLIENT_ID, "x"], azp: "x" })],
    ["過期", () => ({ iat: now() - 60, exp: now() - HOUR })],
    ["簽發太久", () => ({ iat: now() - HOUR })],
    ["簽發時間在未來", () => ({ iat: now() + HOUR, exp: now() + 2 * HOUR })],
    ["沒有 exp", () => ({ exp: undefined })],
    ["沒有 iat", () => ({ iat: undefined })],
    ["沒有 sub", () => ({ sub: undefined })],
    ["沒有 nonce", () => ({ nonce: undefined })],
    ["沒有 email", () => ({ email: undefined })],
    ["email 不是字串", () => ({ email: 1 })],
  ])("應該拒絕：%s", async (_name, over) => {
    reply(200, { id_token: await sign(claims(over())) });
    expect(await exchange()).toEqual({ ok: false });
    expect(logs).toHaveLength(1);
    expect(logs[0]).toContain("階段=idToken");
  });

  it("應該拒絕別把金鑰簽的", async () => {
    reply(200, { id_token: await sign(claims(), other.privateKey) });
    expect(await exchange()).toEqual({ ok: false });
    expect(logs[0]).toContain("ERR_JWS_SIGNATURE_VERIFICATION_FAILED");
  });

  it("應該拒絕 HS256（就算用我們自己的金鑰簽）", async () => {
    const token = await new SignJWT(claims())
      .setProtectedHeader({ alg: "HS256", kid: "k1" })
      .sign(new TextEncoder().encode(SECRETS.clientSecret));
    reply(200, { id_token: token });
    expect(await exchange()).toEqual({ ok: false });
    expect(logs[0]).toContain("ERR_JOSE_ALG_NOT_ALLOWED");
  });

  it("應該拒絕沒有簽章（alg: none）和亂碼", async () => {
    const part = (v: unknown) => Buffer.from(JSON.stringify(v)).toString("base64url");
    for (const token of [`${part({ alg: "none" })}.${part(claims())}.`, "garbage"]) {
      reply(200, { id_token: token });
      expect(await exchange()).toEqual({ ok: false });
    }
  });
});

describe("GoogleOidc.exchange：Google 那邊出錯", () => {
  it("應該在 4xx 時失敗，log 有狀態和認得的錯誤代碼、沒有原文", async () => {
    reply(400, { error: "invalid_grant", error_description: "raw text from google" });
    expect(await exchange()).toEqual({ ok: false });
    expect(logs).toEqual(["[googleLogin] 階段=token HTTP 400 error=invalid_grant"]);
  });

  it("應該把不認得的錯誤代碼寫成 unknown", async () => {
    reply(400, { error: "bad\n[fake] log line" });
    expect(await exchange()).toEqual({ ok: false });
    expect(logs).toEqual(["[googleLogin] 階段=token HTTP 400 error=unknown"]);
  });

  it.each<[string, number, unknown]>([
    ["5xx 回 HTML", 503, "<html>oops</html>"],
    ["200 但沒有 id_token", 200, { access_token: "x" }],
  ])("應該在 %s 時失敗", async (_name, status, body) => {
    reply(status, body);
    expect(await exchange()).toEqual({ ok: false });
    expect(logs[0]).toContain(`階段=token HTTP ${status}`);
  });

  it("應該不跟著轉址走（不把 code、金鑰送去別的地方）", async () => {
    tokenReply = { status: 307, body: "", location: `${base}/elsewhere` };
    expect(await exchange()).toEqual({ ok: false });
  });

  it("應該在一直不回時逾時", async () => {
    tokenReply = "hang";
    expect(await exchange(oidc({ timeoutMs: 50 }))).toEqual({ ok: false });
    expect(logs[0]).toContain("TimeoutError");
  });

  it("應該在 token、公鑰的伺服器連不上時失敗", async () => {
    const down = `${base}/down`;
    reply(200, { id_token: await sign(claims()) });
    expect(await exchange(oidc({ token: down }))).toEqual({ ok: false });
    expect(await exchange(oidc({ jwks: down }))).toEqual({ ok: false });
    expect(logs[1]).toBe("[googleLogin] 階段=idToken 拿不到公鑰");
  });

  it("應該在公鑰回 500 時失敗", async () => {
    jwksStatus = 500;
    reply(200, { id_token: await sign(claims()) });
    expect(await exchange()).toEqual({ ok: false });
  });
});
