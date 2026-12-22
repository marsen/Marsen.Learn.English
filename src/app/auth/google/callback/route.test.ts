import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { VerifyLoginCodeResult } from "@/application/auth/authResult";
import type { AccountRepository } from "@/domain/account/accountRepository";
import type { InviteRepository } from "@/domain/invite/inviteRepository";

const m = vi.hoisted(() => ({
  configured: true,
  cookies: new Map<string, string>(),
  login: vi.fn(),
  claimed: [] as string[],
  invites: null as InviteRepository | null,
  accounts: null as AccountRepository | null,
}));
vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) =>
      m.cookies.has(name) ? { value: m.cookies.get(name) } : undefined,
    set: (name: string, value: string) => m.cookies.set(name, value),
    delete: (c: string | { name: string }) =>
      m.cookies.delete(typeof c === "string" ? c : c.name),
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

/** 邀請的 use case 用真的，資料放記憶體 */
vi.mock("@/infrastructure/di/inviteContainer", async () => {
  const { RecordInvitation } = await import("@/application/invite/recordInvitation");
  const { ResolveInvite } = await import("@/application/invite/resolveInvite");
  return {
    recordInvitation: () =>
      new RecordInvitation(new ResolveInvite(m.invites!, m.accounts!), m.invites!),
  };
});

import { LoginWithGoogle } from "@/application/auth/loginWithGoogle";
import { SignInByEmail } from "@/application/auth/signInByEmail";
import { GrantHoldings } from "@/application/collection/grantHoldings";
import type { ExamSet } from "@/domain/examSet/examSet";
import { InMemoryAccountRepository } from "@/infrastructure/persistence/inMemoryAccountRepository";
import { InMemoryHoldingRepository } from "@/infrastructure/persistence/inMemoryHoldingRepository";
import { InMemoryInviteRepository } from "@/infrastructure/persistence/inMemoryInviteRepository";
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
let accounts: InMemoryAccountRepository;
let invites: InMemoryInviteRepository;
beforeEach(() => {
  m.accounts = accounts = new InMemoryAccountRepository();
  m.invites = invites = new InMemoryInviteRepository();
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

describe("Google 登入 callback：從邀請連結來的（#354）", () => {
  const CODE = "abcDEF012_-z";
  let inviterId: string;

  /** Google 說這個人是 email；註冊、登入走真的 use case */
  const googleSays = (email: string, emailVerified = true) => {
    const login = new LoginWithGoogle(
      {
        authorizationUrl: () => "",
        exchange: async () => ({ ok: true, email, emailVerified }),
      },
      new SignInByEmail(accounts),
    );
    m.login.mockImplementation((input) => login.execute(input));
  };
  const signIn = async () => {
    const { state } = await start(null);
    return callback({ state, code: "c" });
  };

  beforeEach(async () => {
    inviterId = (await accounts.create("inviter@x.test")).id;
    await accounts.addRole(inviterId, "student");
    await invites.createCode(inviterId, CODE);
    m.cookies.set("invite_code", CODE);
  });

  it("新帳號應該記邀請、清 cookie，看考卷時註冊送和受邀送都拿到，邀請人也拿到", async () => {
    googleSays("friend@x.test");
    expect(location(await signIn())).toBe(`${SITE}/zh-TW/exam`);
    const friend = (await accounts.findByEmail("friend@x.test"))!;
    expect(friend.roles).toEqual(["student"]);
    expect(invites.all()).toEqual([
      { inviteeId: friend.id, inviterId, code: CODE, at: expect.any(Date) },
    ]);
    expect(m.cookies.has("invite_code")).toBe(false);

    const sets = Array.from({ length: 9 }, (_, i) => ({
      setId: `s${i}`,
      status: "approved",
      access: "members",
      deletedAt: null,
    })) as ExamSet[];
    const grants = new GrantHoldings(
      new InMemoryHoldingRepository({ list: async () => sets }),
      { signupCount: 3, inviteMax: 5 },
      invites,
    );
    const got = async (id: string) =>
      (await grants.visit((await accounts.findById(id))!, friend.createdAt)).map((g) => [
        g.source,
        g.setIds.length,
      ]);
    expect(await got(friend.id)).toEqual([
      ["signup", 3],
      ["invited", 1],
    ]);
    expect(await got(inviterId)).toContainEqual(["invite", 1]);
  });

  it("既有帳號應該清 cookie、不記邀請；同一台電腦下一個新帳號也不記", async () => {
    await accounts.create("old@x.test");
    googleSays("Old@x.test");
    await signIn();
    expect(m.cookies.has("session")).toBe(true);
    expect(m.cookies.has("invite_code")).toBe(false);
    googleSays("next@x.test");
    await signIn();
    expect(invites.all()).toEqual([]);
  });

  it.each(["zzzzzzzzzzzz", "../../login1", ""])(
    "cookie 裡的碼無效（%j）應該照樣註冊、清 cookie、不記邀請",
    async (code) => {
      m.cookies.set("invite_code", code);
      googleSays("friend@x.test");
      expect(location(await signIn())).toBe(`${SITE}/zh-TW/exam`);
      expect(m.cookies.has("invite_code")).toBe(false);
      expect(invites.all()).toEqual([]);
    },
  );

  it("記邀請失敗應該照樣登入，log 沒有碼", async () => {
    vi.spyOn(invites, "recordInvitation").mockRejectedValue(new Error(`bad ${CODE}`));
    googleSays("friend@x.test");
    expect(location(await signIn())).toBe(`${SITE}/zh-TW/exam`);
    expect(m.cookies.has("session")).toBe(true);
    expect(logs).toHaveLength(1);
    expect(logs[0]).not.toContain(CODE);
  });

  it("沒登入成功（取消、沒驗證、state 不對）應該留著邀請 cookie、不記", async () => {
    googleSays("friend@x.test", false);
    await signIn();
    const cancelled = await start(null);
    await callback({ state: cancelled.state, error: "access_denied" });
    await callback({ state: "a".repeat(43), code: "c" });
    expect(m.cookies.get("invite_code")).toBe(CODE);
    expect(m.cookies.has("session")).toBe(false);
    expect(invites.all()).toEqual([]);
  });
});
