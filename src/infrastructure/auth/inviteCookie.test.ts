import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const store = { get: vi.fn(), set: vi.fn(), delete: vi.fn() };
vi.mock("next/headers", () => ({ cookies: async () => store }));

const load = () => import("./inviteCookie");
const CODE = "abcDEF012_-z";

beforeEach(() => {
  vi.resetAllMocks();
  vi.resetModules();
});
afterEach(() => {
  vi.unstubAllEnvs();
});

describe("邀請碼的 cookie", () => {
  it("應該存 14 天、httpOnly、SameSite=Lax、整站", async () => {
    await (await load()).setInviteCookie(CODE);
    expect(store.set).toHaveBeenCalledWith("invite_code", CODE, {
      httpOnly: true,
      secure: false,
      sameSite: "lax",
      path: "/",
      maxAge: 14 * 24 * 60 * 60,
    });
  });

  it("應該在正式環境只走 https", async () => {
    vi.stubEnv("NODE_ENV", "production");
    await (await load()).setInviteCookie(CODE);
    expect(store.set.mock.calls[0][2]).toMatchObject({ secure: true });
  });

  it("應該讀完就刪，格式錯的也刪", async () => {
    const { takeInviteCode } = await load();
    for (const value of [CODE, "bad", ""]) {
      store.delete.mockClear();
      store.get.mockReturnValue({ value });
      expect(await takeInviteCode()).toBe(value);
      expect(store.delete).toHaveBeenCalledWith("invite_code");
    }
  });

  it("應該在只讀時不刪；沒有 cookie 回 null", async () => {
    const { readInviteCode, takeInviteCode } = await load();
    store.get.mockReturnValue({ value: CODE });
    expect(await readInviteCode()).toBe(CODE);
    store.get.mockReturnValue(undefined);
    expect(await readInviteCode()).toBeNull();
    expect(await takeInviteCode()).toBeNull();
    expect(store.delete).not.toHaveBeenCalled();
  });
});
