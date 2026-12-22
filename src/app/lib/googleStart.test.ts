import { beforeEach, describe, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({
  googleLogin: undefined as object | undefined,
  userAgent: null as string | null,
  headersRead: 0,
  start: async () => {},
}));
vi.mock("@/infrastructure/config/env", () => ({
  env: {
    get googleLogin() {
      return m.googleLogin;
    },
  },
}));
vi.mock("next/headers", () => ({
  headers: async () => {
    m.headersRead += 1;
    return new Headers(m.userAgent ? { "user-agent": m.userAgent } : {});
  },
}));
vi.mock("@/app/actions/googleLogin", () => ({ startGoogleLoginAction: m.start }));

import { googleStart } from "./googleStart";

beforeEach(() => {
  m.googleLogin = { clientId: "id", clientSecret: "secret" };
  m.userAgent = "Mozilla/5.0 Chrome/131.0.0.0";
  m.headersRead = 0;
});

describe("googleStart", () => {
  it("應該在有設金鑰時給 action", async () => {
    expect(await googleStart()).toBe(m.start);
  });

  it("應該在沒設金鑰時不給，也不讀請求標頭", async () => {
    m.googleLogin = undefined;
    expect(await googleStart()).toBeUndefined();
    expect(m.headersRead).toBe(0);
  });

  it("應該在 LINE 內建瀏覽器裡不給", async () => {
    m.userAgent = "Mozilla/5.0 (iPhone) Safari Line/14.19.0";
    expect(await googleStart()).toBeUndefined();
  });
});
