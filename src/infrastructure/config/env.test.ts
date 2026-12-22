import { afterEach, describe, expect, it, vi } from "vitest";

/** env.ts 在載入時驗證，每次都重新載入 */
const load = () => import("./env");

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe("env 註冊送幾份考卷（#370）", () => {
  it("應該讀進份數", async () => {
    vi.stubEnv("SIGNUP_GRANT_COUNT", "3");
    const { env } = await load();
    expect(env.signupGrantCount).toBe(3);
  });

  it("應該在沒設時載入失敗", async () => {
    vi.stubEnv("SIGNUP_GRANT_COUNT", undefined);
    await expect(load()).rejects.toThrow("SIGNUP_GRANT_COUNT");
  });

  it.each(["0", "2.5", "-1", "abc"])("應該拒絕不是正整數的值「%s」", async (value) => {
    vi.stubEnv("SIGNUP_GRANT_COUNT", value);
    await expect(load()).rejects.toThrow("SIGNUP_GRANT_COUNT");
  });
});

describe("env 邀請朋友最多拿幾份考卷（#354）", () => {
  it("應該讀進份數", async () => {
    vi.stubEnv("INVITE_GRANT_MAX", "5");
    const { env } = await load();
    expect(env.inviteGrantMax).toBe(5);
  });

  it("應該在沒設時載入失敗，寫出變數名稱", async () => {
    vi.stubEnv("INVITE_GRANT_MAX", undefined);
    await expect(load()).rejects.toThrow("INVITE_GRANT_MAX");
  });

  it.each(["", "0", "2.5", "-1", "abc"])(
    "應該拒絕不是正整數的值「%s」",
    async (value) => {
      vi.stubEnv("INVITE_GRANT_MAX", value);
      await expect(load()).rejects.toThrow("INVITE_GRANT_MAX");
    },
  );
});

describe("env 登入碼寄送上限", () => {
  it("應該讀進三個上限", async () => {
    vi.stubEnv("LOGIN_EMAIL_COOLDOWN_SECONDS", "60");
    vi.stubEnv("LOGIN_EMAIL_MAX_PER_HOUR", "5");
    vi.stubEnv("LOGIN_IP_MAX_PER_HOUR", "20");
    const { env } = await load();
    expect(env.loginSendLimits).toEqual({
      emailCooldownSeconds: 60,
      emailMaxPerHour: 5,
      ipMaxPerHour: 20,
    });
  });

  it.each([
    "LOGIN_EMAIL_COOLDOWN_SECONDS",
    "LOGIN_EMAIL_MAX_PER_HOUR",
    "LOGIN_IP_MAX_PER_HOUR",
  ])("應該在沒設 %s 時載入失敗", async (name) => {
    vi.stubEnv(name, undefined);
    await expect(load()).rejects.toThrow(name);
  });

  it.each(["", "0", "-1", "1.5", "abc", " 5"])(
    "應該拒絕不是正整數的值「%s」",
    async (value) => {
      vi.stubEnv("LOGIN_EMAIL_MAX_PER_HOUR", value);
      await expect(load()).rejects.toThrow("LOGIN_EMAIL_MAX_PER_HOUR");
    },
  );
});

describe("env 用 Google 登入（#386）", () => {
  it("應該在兩個都沒設時照常載入，沒有 Google 登入", async () => {
    vi.stubEnv("GOOGLE_CLIENT_ID", undefined);
    vi.stubEnv("GOOGLE_CLIENT_SECRET", undefined);
    const { env } = await load();
    expect(env.googleLogin).toBeUndefined();
  });

  it("應該在兩個都設時讀進來", async () => {
    vi.stubEnv("GOOGLE_CLIENT_ID", "id");
    vi.stubEnv("GOOGLE_CLIENT_SECRET", "secret");
    const { env } = await load();
    expect(env.googleLogin).toEqual({ clientId: "id", clientSecret: "secret" });
  });

  it.each([
    ["id", undefined],
    [undefined, "secret"],
  ])("應該在只設一個時載入失敗，並說要一起設", async (id, secret) => {
    vi.stubEnv("GOOGLE_CLIENT_ID", id);
    vi.stubEnv("GOOGLE_CLIENT_SECRET", secret);
    await expect(load()).rejects.toThrow(
      "GOOGLE_CLIENT_ID、GOOGLE_CLIENT_SECRET 要一起設定",
    );
  });
});
