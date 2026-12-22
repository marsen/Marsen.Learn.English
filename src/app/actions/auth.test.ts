import { beforeEach, describe, expect, it, vi } from "vitest";

/** 記下呼叫順序；各個 use case 用假的，RecordInvitation 用真的（失敗隔離在它裡面） */
const m = vi.hoisted(() => ({
  calls: [] as string[],
  cookies: new Map<string, string>(),
  verify: vi.fn(),
  recorded: vi.fn(),
  claimed: [] as string[],
}));

vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) =>
      m.cookies.has(name) ? { value: m.cookies.get(name) } : undefined,
    set: (name: string, value: string) => {
      m.calls.push(`set ${name}`);
      m.cookies.set(name, value);
    },
    delete: (name: string) => {
      m.calls.push(`delete ${name}`);
      m.cookies.delete(name);
    },
  }),
}));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`REDIRECT ${url}`);
  },
}));
vi.mock("next-intl/server", () => ({ getLocale: async () => "zh-TW" }));
vi.mock("@/infrastructure/di/authContainer", () => ({
  verifyLoginCode: () => ({ execute: m.verify }),
  requestLoginCode: vi.fn(),
  devLoginCodeFor: vi.fn(),
  getAccountRepository: () => ({
    findById: async (id: string) => ({ id, roles: ["student"] }),
  }),
}));
vi.mock("@/infrastructure/di/examSetContainer", () => ({
  claimGuestAttempts: () => ({
    execute: async () => {
      m.calls.push("claim");
      return m.claimed;
    },
  }),
  settleOverdueAttempts: () => ({ execute: async () => {} }),
}));
vi.mock("@/infrastructure/di/inviteContainer", async () => {
  const { RecordInvitation } = await import("@/application/invite/recordInvitation");
  const { ResolveInvite } = await import("@/application/invite/resolveInvite");
  return {
    recordInvitation: () =>
      new RecordInvitation(
        new ResolveInvite(
          { ownerOfActiveCode: async () => "inviter" },
          {
            findById: async (id) => ({
              id,
              email: "i@x.test",
              roles: ["student"],
              createdAt: new Date(0),
            }),
          },
        ),
        { recordInvitation: m.recorded },
      ),
  };
});

import { verifyLoginCodeAction } from "./auth";

const CODE = "abcDEF012_-z";

function submit(redirect?: string) {
  const form = new FormData();
  form.set("email", "friend@x.test");
  form.set("code", "123456");
  if (redirect) form.set("redirect", redirect);
  return verifyLoginCodeAction({}, form);
}

const loggedIn = (isNew: boolean) =>
  m.verify.mockResolvedValue({ ok: true, accountId: "friend", isNew, guestId: null });

beforeEach(() => {
  vi.restoreAllMocks();
  m.calls = [];
  m.claimed = [];
  m.cookies = new Map([["invite_code", CODE]]);
  m.verify.mockReset();
  m.recorded.mockReset().mockImplementation(async () => {
    m.calls.push("record");
    return true;
  });
});

describe("verifyLoginCodeAction：邀請（#354）", () => {
  it("應該照順序：設 session → 刪 cookie → 記邀請 → 認領作答 → 導頁", async () => {
    loggedIn(true);
    await expect(submit()).rejects.toThrow("REDIRECT /zh-TW/exam");
    expect(m.calls).toEqual(["set session", "delete invite_code", "record", "claim"]);
    expect(m.recorded).toHaveBeenCalledWith(
      expect.objectContaining({ inviteeId: "friend", inviterId: "inviter", code: CODE }),
    );
  });

  it("應該讓舊帳號登入也用掉 cookie，但不記邀請、登入照常", async () => {
    loggedIn(false);
    await expect(submit()).rejects.toThrow("REDIRECT /zh-TW/exam");
    expect(m.cookies.has("invite_code")).toBe(false);
    expect(m.recorded).not.toHaveBeenCalled();
  });

  it("應該在同一台電腦接著註冊下一個新帳號時不再記", async () => {
    loggedIn(false);
    await expect(submit()).rejects.toThrow("REDIRECT");
    loggedIn(true);
    await expect(submit()).rejects.toThrow("REDIRECT");
    expect(m.recorded).not.toHaveBeenCalled();
  });

  it("應該在登入碼輸錯時不動 cookie、不記邀請", async () => {
    const error = { code: "wrongCode", remaining: 2 };
    m.verify.mockResolvedValue({ ok: false, error });
    expect(await submit()).toEqual({ error });
    expect(m.calls).toEqual([]);
    expect(m.cookies.get("invite_code")).toBe(CODE);
  });

  it("應該在記邀請失敗時照樣登入、認領作答、回成績頁，cookie 也用掉", async () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    m.recorded.mockRejectedValue(new Error(`params: ${CODE}`));
    m.claimed = ["attempt-1"];
    loggedIn(true);
    await expect(submit("/exam/result/attempt-1")).rejects.toThrow(
      "REDIRECT /zh-TW/exam/result/attempt-1",
    );
    expect(m.calls).toEqual(["set session", "delete invite_code", "claim"]);
    const line = log.mock.calls.flat().join(" ");
    expect(line).toContain("friend");
    expect(line).not.toContain(CODE);
    expect(line).not.toContain("friend@x.test");
  });

  it("應該在沒有邀請 cookie 時跟原本一樣", async () => {
    m.cookies.clear();
    loggedIn(true);
    await expect(submit()).rejects.toThrow("REDIRECT /zh-TW/exam");
    expect(m.calls).toEqual(["set session", "claim"]);
  });
});
