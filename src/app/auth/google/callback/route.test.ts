import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { VerifyLoginCodeResult } from "@/application/auth/authResult";

const m = vi.hoisted(() => ({
  configured: true,
  cookies: new Map<string, string>(),
  login: vi.fn(),
  claimed: [] as string[],
}));
vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) =>
      m.cookies.has(name) ? { value: m.cookies.get(name) } : undefined,
    set: (name: string, value: string) => m.cookies.set(name, value),
    delete: ({ name }: { name: string }) => m.cookies.delete(name),
  }),
}));
vi.mock("@/infrastructure/di/authContainer", () => ({
  googleLogin: () => (m.configured ? { login: { execute: m.login } } : null),
  getAccountRepository: () => ({
    findById: async (id: string) => ({ id, roles: ["student"] }),
  }),
}));
vi.mock("@/infrastructure/di/examSetContainer", () => ({
  claimGuestAttempts: () => ({ execute: async () => m.claimed }),
  settleOverdueAttempts: () => ({ execute: async () => {} }),
}));

import { env } from "@/infrastructure/config/env";
import { beginGoogleLogin } from "@/infrastructure/auth/googleLoginFlow";
import { verifySessionToken } from "@/infrastructure/auth/session";
import { GET } from "./route";

/** 請求的 Host 是別的，導向還是要用 SITE_URL */
const callback = (query: Record<string, string>) =>
  GET(
    new NextRequest(
      `http://evil.example/auth/google/callback?${new URLSearchParams(query)}`,
    ),
  );
const start = (redirectTo: string | null = "/exam/history") =>
  beginGoogleLogin({ redirectTo, locale: "zh-TW" });
const location = (r: Response) => r.headers.get("location");

const SITE = new URL(env.siteUrl).origin;
const FAILED = `${SITE}/zh-TW/login?error=googleFailed&redirect=%2Fexam%2Fhistory`;
const success: VerifyLoginCodeResult = {
  ok: true,
  accountId: "acc-1",
  isNew: false,
  guestId: null,
};

let logs: string[];
beforeEach(() => {
  m.configured = true;
  m.cookies.clear();
  m.claimed = [];
  m.login.mockReset().mockResolvedValue(success);
  logs = [];
  vi.spyOn(console, "error").mockImplementation((...args) => {
    logs.push(args.join(" "));
  });
});

describe("Google 登入 callback：成功", () => {
  it("應該設 session、回原本的頁面和語言，不留快取、不帶 Referer", async () => {
    const { state, nonce } = await start();
    const r = await callback({ state, code: "c1" });
    expect(r.status).toBe(303);
    expect(location(r)).toBe(`${SITE}/zh-TW/exam/history`);
    expect(r.headers.get("cache-control")).toBe("no-store");
    expect(r.headers.get("referrer-policy")).toBe("no-referrer");
    expect(await verifySessionToken(m.cookies.get("session")!)).toEqual({ sub: "acc-1" });
    expect(m.login).toHaveBeenCalledWith({
      code: "c1",
      nonce,
      codeVerifier: expect.stringMatching(/^[A-Za-z0-9_-]{43}$/),
    });
  });

  it("沒有原本的頁面時：有認領到作答就去成績頁，沒有就考卷清單", async () => {
    const first = await start(null);
    expect(location(await callback({ state: first.state, code: "c" }))).toBe(
      `${SITE}/zh-TW/exam`,
    );
    m.claimed = ["attempt-1"];
    const second = await start(null);
    expect(location(await callback({ state: second.state, code: "c" }))).toBe(
      `${SITE}/zh-TW/exam/result/attempt-1`,
    );
  });

  it.each(["https://evil.example", "//evil.example", "/\\evil.example"])(
    "就算 cookie 裡有不合格的去處 %s，也應該留在站內",
    async (bad) => {
      const { state } = await start(bad);
      expect(location(await callback({ state, code: "c" }))).toBe(`${SITE}/zh-TW/exam`);
    },
  );

  it("應該用一次就失效：重整同一個網址不會再登入，別的分頁的 cookie 不動", async () => {
    const mine = await start();
    const otherTab = await start();
    await callback({ state: mine.state, code: "c" });
    const again = await callback({ state: mine.state, code: "c" });
    expect(location(again)).toBe(`${SITE}/login?error=googleFailed`);
    expect(m.login).toHaveBeenCalledTimes(1);
    expect(location(await callback({ state: otherTab.state, code: "c" }))).toBe(
      `${SITE}/zh-TW/exam/history`,
    );
  });
});

describe("Google 登入 callback：沒有登入", () => {
  /** 每一種失敗都不能有 session */
  const expectNoSession = () => expect(m.cookies.has("session")).toBe(false);

  it("沒設金鑰應該回 404", async () => {
    m.configured = false;
    expect((await callback({ state: "x", code: "c" })).status).toBe(404);
    expectNoSession();
  });

  it.each<Record<string, string>>([
    {},
    { code: "c" },
    { state: "short", code: "c" },
    { state: "a".repeat(43), code: "c" },
    { state: "a".repeat(43), error: "access_denied" },
  ])("沒有對應的登入（%j）應該回登入頁，語言交給 proxy 補", async (query) => {
    await start();
    expect(location(await callback(query))).toBe(`${SITE}/login?error=googleFailed`);
    expect(m.login).not.toHaveBeenCalled();
    expectNoSession();
  });

  it("在 Google 按取消應該回登入頁、不帶錯誤、保留去處", async () => {
    const { state } = await start();
    const r = await callback({ state, error: "access_denied" });
    expect(location(r)).toBe(`${SITE}/zh-TW/login?redirect=%2Fexam%2Fhistory`);
    expect(logs).toEqual([]);
    expectNoSession();
  });

  it("取消而且沒有去處時，網址應該是乾淨的登入頁", async () => {
    const { state } = await start(null);
    expect(location(await callback({ state, error: "access_denied" }))).toBe(
      `${SITE}/zh-TW/login`,
    );
  });

  it("Google 回別的錯誤、沒有 code 應該算沒有完成，log 不寫外來文字", async () => {
    const a = await start();
    expect(location(await callback({ state: a.state, error: "x\ny", code: "c" }))).toBe(
      FAILED,
    );
    const b = await start();
    expect(location(await callback({ state: b.state }))).toBe(FAILED);
    expect(logs).toEqual([
      "[googleLogin] 階段=authorize error=unknown",
      "[googleLogin] 階段=authorize error=unknown",
    ]);
    expect(m.login).not.toHaveBeenCalled();
    expectNoSession();
  });

  it.each(["googleFailed", "googleEmailUnverified"])(
    "登入結果是 %s 應該帶著代碼和去處回登入頁",
    async (code) => {
      m.login.mockResolvedValue({ ok: false, error: { code } });
      const { state } = await start();
      expect(location(await callback({ state, code: "c" }))).toBe(
        `${SITE}/zh-TW/login?error=${code}&redirect=%2Fexam%2Fhistory`,
      );
      expectNoSession();
    },
  );

  it("log 應該不寫 state、code", async () => {
    await callback({ state: "b".repeat(43), code: "secret-code" });
    expect(logs).toHaveLength(1);
    expect(logs[0]).not.toContain("bbbb");
    expect(logs[0]).not.toContain("secret-code");
  });
});
