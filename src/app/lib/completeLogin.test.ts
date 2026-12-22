import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Role } from "@/domain/account/role";
import { env } from "@/infrastructure/config/env";
import { verifySessionToken } from "@/infrastructure/auth/session";

/** 記下呼叫順序；use case 用假的 */
const m = vi.hoisted(() => ({
  calls: [] as string[],
  cookies: new Map<string, string>(),
  options: {} as Record<string, unknown>,
  claimed: [] as string[],
  claimInput: undefined as unknown,
  roles: [] as string[],
  recordInput: undefined as unknown,
}));

vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) =>
      m.cookies.has(name) ? { value: m.cookies.get(name) } : undefined,
    set: (name: string, value: string, options: Record<string, unknown>) => {
      m.calls.push(`set ${name}`);
      m.cookies.set(name, value);
      m.options = options;
    },
    delete: (name: string) => {
      m.calls.push(`delete ${name}`);
      m.cookies.delete(name);
    },
  }),
}));
vi.mock("@/infrastructure/di/authContainer", () => ({
  getAccountRepository: () => ({
    findById: async (id: string) => ({ id, roles: m.roles }),
  }),
}));
vi.mock("@/infrastructure/di/examSetContainer", () => ({
  claimGuestAttempts: () => ({
    execute: async (input: unknown) => {
      m.calls.push("claim");
      m.claimInput = input;
      return m.claimed;
    },
  }),
  settleOverdueAttempts: () => ({
    execute: async () => {
      m.calls.push("settle");
    },
  }),
}));

vi.mock("@/infrastructure/di/inviteContainer", () => ({
  recordInvitation: () => ({
    execute: async (input: unknown) => {
      m.calls.push("invite");
      m.recordInput = input;
    },
  }),
}));

import { completeLogin } from "./completeLogin";

const complete = (redirectTo: unknown = undefined, guestId: string | null = null) =>
  completeLogin({ login: { accountId: "acc-1", isNew: false, guestId }, redirectTo });

beforeEach(() => {
  m.calls = [];
  m.cookies.clear();
  m.claimed = [];
  m.roles = ["student"] satisfies Role[];
});

describe("completeLogin", () => {
  it("應該照順序：設 session → 記邀請 → 認領 → 結算，帶去最近一次的成績", async () => {
    m.claimed = ["attempt-2", "attempt-1"];
    expect(await complete()).toBe("/exam/result/attempt-2");
    expect(m.calls).toEqual(["set session", "invite", "claim", "settle"]);
  });

  it.each([true, false])(
    "應該先刪邀請 cookie 再記邀請，碼和是不是新帳號（%s）原樣交給 use case（#354）",
    async (isNew) => {
      m.cookies.set("invite_code", "abcDEF012_-z");
      await completeLogin({
        login: { accountId: "acc-1", isNew, guestId: null },
        redirectTo: null,
      });
      expect(m.calls).toEqual(["set session", "delete invite_code", "invite", "claim"]);
      expect(m.recordInput).toEqual({ accountId: "acc-1", isNew, code: "abcDEF012_-z" });
      expect(m.cookies.has("invite_code")).toBe(false);
    },
  );

  it("應該設新的 session（蓋掉原本的），httpOnly、7 天", async () => {
    m.cookies.set("session", "planted-by-someone");
    await complete();
    expect(await verifySessionToken(m.cookies.get("session")!)).toEqual({ sub: "acc-1" });
    expect(m.options).toEqual({
      httpOnly: true,
      secure: false,
      sameSite: "lax",
      path: "/",
      maxAge: 7 * 24 * 3600,
    });
  });

  it("正式環境的 session cookie 應該只走 https", async () => {
    const original = env.isProduction;
    (env as { isProduction: boolean }).isProduction = true;
    try {
      await complete();
      expect(m.options).toMatchObject({ secure: true, httpOnly: true });
    } finally {
      (env as { isProduction: boolean }).isProduction = original;
    }
  });

  it("應該用申請時和現在這個瀏覽器兩個來源認領", async () => {
    m.cookies.set("guest_key", "k");
    await complete(undefined, "guest-from-code");
    expect(m.claimInput).toEqual({
      accountId: "acc-1",
      guestIds: ["guest-from-code", expect.stringMatching(/^[0-9a-f]{64}$/)],
    });
  });

  it("應該優先回原本要去的頁面，認領、結算照做", async () => {
    m.claimed = ["attempt-1"];
    expect(await complete("/exam/history?x=1")).toBe("/exam/history?x=1");
    expect(m.calls).toEqual(["set session", "invite", "claim", "settle"]);
  });

  it.each(["https://evil.example", "//evil.example", "/%2Fevil.example", "/login", null])(
    "應該忽略不合格的去處 %j",
    async (redirectTo) => {
      expect(await complete(redirectTo)).toBe("/exam");
    },
  );

  it.each<[Role[], string]>([
    [["admin"], "/admin"],
    [["teacher"], "/admin"],
    [["student"], "/exam"],
    [[], "/exam"],
  ])("沒有去處時，角色 %j 應該到 %s", async (roles, path) => {
    m.roles = roles;
    expect(await complete()).toBe(path);
    expect(m.calls).toEqual(["set session", "invite", "claim"]);
  });
});
