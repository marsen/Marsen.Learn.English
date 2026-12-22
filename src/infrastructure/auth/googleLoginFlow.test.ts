import { SignJWT } from "jose";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { env } from "@/infrastructure/config/env";
import { codeChallengeOf } from "./googleOidc";
import { createSessionToken, verifySessionToken } from "./session";

type SetOptions = Record<string, unknown>;
const jar = vi.hoisted(() => ({
  values: new Map<string, string>(),
  options: new Map<string, SetOptions>(),
  deleted: [] as unknown[],
}));
vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) =>
      jar.values.has(name) ? { value: jar.values.get(name) } : undefined,
    set: (name: string, value: string, options: SetOptions) => {
      jar.values.set(name, value);
      jar.options.set(name, options);
    },
    delete: (arg: { name: string; path: string }) => {
      jar.deleted.push(arg);
      jar.values.delete(arg.name);
    },
  }),
}));

import {
  beginGoogleLogin,
  createFlowToken,
  takeGoogleLogin,
  verifyFlowToken,
  type GoogleLoginFlow,
} from "./googleLoginFlow";

const flow: GoogleLoginFlow = {
  state: "s".repeat(43),
  nonce: "n",
  verifier: "v",
  redirectTo: "/exam/result/a1",
  locale: "zh-TW",
};
const key = new TextEncoder().encode(env.authSecret);

beforeEach(() => {
  jar.values.clear();
  jar.options.clear();
  jar.deleted = [];
});

const begin = (redirectTo: string | null = "/exam/history") =>
  beginGoogleLogin({ redirectTo, locale: "en" });

describe("beginGoogleLogin", () => {
  it("應該寫一個只有 callback 收得到、10 分鐘的 httpOnly cookie", async () => {
    const { state } = await begin();
    const name = `google_login_${state.slice(0, 12)}`;
    expect([...jar.values.keys()]).toEqual([name]);
    expect(jar.options.get(name)).toEqual({
      httpOnly: true,
      secure: false,
      sameSite: "lax",
      path: "/auth/google/callback",
      maxAge: 600,
    });
  });

  it("應該每次都產生新的 state、nonce、verifier", async () => {
    const [a, b] = [await begin(), await begin()];
    expect(a.state).toMatch(/^[A-Za-z0-9_-]{43}$/);
    expect(a.nonce).toMatch(/^[A-Za-z0-9_-]{43}$/);
    expect(new Set([a.state, b.state, a.nonce, b.nonce]).size).toBe(4);
    expect(a.codeChallenge).not.toBe(b.codeChallenge);
  });

  it("應該不帶太長的去處，其他照常", async () => {
    const { state } = await begin("/" + "a".repeat(1500));
    const taken = await takeGoogleLogin(state);
    expect(taken?.state).toBe(state);
    expect(taken?.redirectTo).toBeUndefined();
  });
});

describe("takeGoogleLogin", () => {
  it("應該拿回去處、語言和跟 challenge 對得起來的 verifier", async () => {
    const started = await begin();
    const taken = await takeGoogleLogin(started.state);
    expect(taken).toMatchObject({
      state: started.state,
      nonce: started.nonce,
      redirectTo: "/exam/history",
      locale: "en",
    });
    expect(codeChallengeOf(taken!.verifier)).toBe(started.codeChallenge);
  });

  it("應該用一次就刪（刪的時候帶 path），第二次拿不到；別的分頁的不動", async () => {
    const mine = await begin();
    const otherTab = await begin();
    await takeGoogleLogin(mine.state);
    expect(jar.deleted).toEqual([
      {
        name: `google_login_${mine.state.slice(0, 12)}`,
        path: "/auth/google/callback",
      },
    ]);
    expect(await takeGoogleLogin(mine.state)).toBeNull();
    expect((await takeGoogleLogin(otherTab.state))?.state).toBe(otherTab.state);
  });

  it("應該拒絕前 12 字一樣、後面不同的 state", async () => {
    const { state } = await begin();
    const forged = state.slice(0, 12) + "x".repeat(31);
    expect(await takeGoogleLogin(forged)).toBeNull();
  });

  it.each([null, "", "short", "a".repeat(44), "a".repeat(42) + ";"])(
    "應該在 state 格式不對（%j）時不碰 cookie",
    async (state) => {
      await begin();
      expect(await takeGoogleLogin(state)).toBeNull();
      expect(jar.deleted).toEqual([]);
    },
  );
});

describe("流程 token", () => {
  it("應該能驗證自己簽的", async () => {
    expect(await verifyFlowToken(await createFlowToken(flow))).toEqual(flow);
  });

  it("應該不能當 session 用（同一把 AUTH_SECRET）", async () => {
    expect(await verifySessionToken(await createFlowToken(flow))).toBeNull();
  });

  it("session 應該不能當流程 token 用", async () => {
    expect(await verifyFlowToken(await createSessionToken("account-1"))).toBeNull();
  });

  const signed = (over: { aud?: string; exp?: string | null; secret?: Uint8Array }) => {
    const jwt = new SignJWT({ ...flow }).setProtectedHeader({ alg: "HS256" });
    if (over.aud) jwt.setAudience(over.aud);
    if (over.exp !== null) jwt.setExpirationTime(over.exp ?? "1h");
    return jwt.sign(over.secret ?? key);
  };

  it("應該拒絕過期、沒有期限、沒有 aud、別的 aud、別把金鑰簽的", async () => {
    const aud = "google-login";
    // 對照組：同樣的做法、條件都對就會過
    expect(await verifyFlowToken(await signed({ aud }))).toEqual(flow);
    for (const bad of [
      { aud, exp: "1h ago" },
      { aud, exp: null },
      {},
      { aud: "other" },
      { aud, secret: new TextEncoder().encode("another-secret") },
    ])
      expect(await verifyFlowToken(await signed(bad))).toBeNull();
    expect(await verifyFlowToken("garbage")).toBeNull();
  });
});
