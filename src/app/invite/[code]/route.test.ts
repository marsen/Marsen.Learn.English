import { beforeEach, describe, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({
  set: vi.fn(),
  delete: vi.fn(),
  locale: "zh-TW",
}));
vi.mock("next/headers", () => ({
  cookies: async () => ({ set: m.set, delete: m.delete }),
}));
vi.mock("next-intl/server", () => ({ getLocale: async () => m.locale }));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`REDIRECT ${url}`);
  },
}));

import { GET } from "./route";

const open = (code: string, query = "") =>
  GET(new Request(`http://localhost:3100/invite/x${query}`), {
    params: Promise.resolve({ code }),
  });

beforeEach(() => {
  vi.clearAllMocks();
  m.locale = "zh-TW";
});

describe("GET /invite/<碼>", () => {
  it("應該在格式對時設 cookie，導到登入頁（這裡沒有接資料庫，只看格式）", async () => {
    await expect(open("abcDEF012_-z")).rejects.toThrow("REDIRECT /zh-TW/login?invite=1");
    expect(m.set).toHaveBeenCalledWith("invite_code", "abcDEF012_-z", expect.anything());
    expect(m.delete).not.toHaveBeenCalled();
  });

  it("應該在格式錯時清掉之前的碼（不退回前一條），一樣導到登入頁", async () => {
    await expect(open("bad-code")).rejects.toThrow("REDIRECT /zh-TW/login?invite=1");
    expect(m.set).not.toHaveBeenCalled();
    expect(m.delete).toHaveBeenCalledWith("invite_code");
  });

  it("應該導到訪客的語言，不理會網址上的參數", async () => {
    m.locale = "en";
    await expect(
      open("abcDEF012_-z", "?next=https://evil.com&redirect=/admin"),
    ).rejects.toThrow(/^REDIRECT \/en\/login\?invite=1$/);
  });
});
