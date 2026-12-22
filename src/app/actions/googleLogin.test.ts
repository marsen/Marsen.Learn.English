import { beforeEach, describe, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({
  configured: true,
  cookies: new Map<string, string>(),
}));
vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) =>
      m.cookies.has(name) ? { value: m.cookies.get(name) } : undefined,
    set: (name: string, value: string) => m.cookies.set(name, value),
    delete: ({ name }: { name: string }) => m.cookies.delete(name),
  }),
}));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`REDIRECT ${url}`);
  },
}));
vi.mock("next-intl/server", () => ({ getLocale: async () => "zh-TW" }));
vi.mock("@/infrastructure/di/authContainer", async () => {
  const { GOOGLE_ENDPOINTS, GoogleOidc } =
    await import("@/infrastructure/auth/googleOidc");
  const provider = new GoogleOidc({
    clientId: "id",
    clientSecret: "secret",
    redirectUri: "http://localhost:3100/auth/google/callback",
    endpoints: GOOGLE_ENDPOINTS,
  });
  return { googleLogin: () => (m.configured ? { provider } : null) };
});

import { takeGoogleLogin } from "@/infrastructure/auth/googleLoginFlow";
import { startGoogleLoginAction } from "./googleLogin";

/** 按下按鈕，回傳被導去哪 */
async function press(redirectTo?: string): Promise<string> {
  const form = new FormData();
  if (redirectTo) form.set("redirect", redirectTo);
  const error: Error = await startGoogleLoginAction(form).then(
    () => new Error("沒有導向"),
    (e) => e,
  );
  return error.message.replace("REDIRECT ", "");
}

beforeEach(() => {
  m.configured = true;
  m.cookies.clear();
});

describe("startGoogleLoginAction", () => {
  it("應該導去 Google，回來時用網址上的 state 拿得到去處和語言", async () => {
    const url = new URL(await press("/exam/result/a1"));
    expect(url.origin).toBe("https://accounts.google.com");
    expect(url.searchParams.get("client_id")).toBe("id");
    const flow = await takeGoogleLogin(url.searchParams.get("state"));
    expect(flow).toMatchObject({ redirectTo: "/exam/result/a1", locale: "zh-TW" });
    expect(flow?.nonce).toBe(url.searchParams.get("nonce"));
    expect(url.href).not.toContain(flow?.verifier);
  });

  it("應該不記站外的去處", async () => {
    const url = new URL(await press("https://evil.example/x"));
    const flow = await takeGoogleLogin(url.searchParams.get("state"));
    expect(flow).not.toBeNull();
    expect(flow?.redirectTo).toBeUndefined();
  });

  it("應該在沒設金鑰時回登入頁，不寫 cookie", async () => {
    m.configured = false;
    expect(await press()).toBe("/zh-TW/login?error=googleFailed");
    expect(m.cookies.size).toBe(0);
  });
});
