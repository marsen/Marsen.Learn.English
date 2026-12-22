import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../messages/zh-TW.json";

const m = vi.hoisted(() => ({
  account: null as { id: string } | null,
  cookie: null as string | null,
  valid: false,
  lookupError: null as Error | null,
  cookieChanged: vi.fn(),
  trial: { setId: "full-01" } as { setId: string } | null,
  google: false,
}));
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`REDIRECT ${url}`);
  },
  usePathname: () => "/zh-TW/login",
}));
vi.mock("next-intl/server", () => ({
  getLocale: async () => "zh-TW",
  getTranslations: async () => (id: string) => id,
}));
vi.mock("@/app/actions/auth", () => ({
  requestLoginCodeAction: async () => ({}),
  verifyLoginCodeAction: async () => ({}),
}));
vi.mock("@/app/lib/googleStart", () => ({
  googleStart: async () => (m.google ? async () => {} : undefined),
}));
vi.mock("@/infrastructure/auth/currentAccount", () => ({
  getCurrentAccount: async () => m.account,
}));
vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) =>
      name === "invite_code" && m.cookie !== null ? { value: m.cookie } : undefined,
    set: m.cookieChanged,
    delete: m.cookieChanged,
  }),
}));
vi.mock("@/infrastructure/di/examSetContainer", () => ({
  getTrialExam: () => ({ execute: async () => m.trial }),
}));
vi.mock("@/infrastructure/di/inviteContainer", async () => {
  const { ResolveInvite } = await import("@/application/invite/resolveInvite");
  return {
    resolveInvite: () =>
      new ResolveInvite(
        {
          ownerOfActiveCode: async () => {
            if (m.lookupError) throw m.lookupError;
            return m.valid ? "inviter-id" : null;
          },
        },
        {
          findById: async (id) => ({
            id,
            email: "inviter@x.test",
            roles: ["student"],
            createdAt: new Date(0),
          }),
        },
      ),
  };
});

import LoginPage, { generateMetadata } from "./page";

const { login } = messages;
type Query = { redirect?: string; invite?: string; error?: string };

async function render(query: Query = {}) {
  const page = await LoginPage({ searchParams: Promise.resolve(query) });
  return renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
      {page}
    </NextIntlClientProvider>,
  );
}

beforeEach(() => {
  m.account = null;
  m.cookie = null;
  m.valid = false;
  m.lookupError = null;
  m.cookieChanged.mockClear();
  m.trial = { setId: "full-01" };
  m.google = false;
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("登入頁的四種狀態（#354）", () => {
  it("① 已經登入：照舊導走，不管有沒有邀請", async () => {
    m.account = { id: "a1" };
    m.cookie = "abcDEF012_-z";
    m.valid = true;
    await expect(render({ invite: "1" })).rejects.toThrow("REDIRECT /zh-TW/admin");
    await expect(render({ redirect: "/exam/history" })).rejects.toThrow(
      "REDIRECT /zh-TW/exam/history",
    );
  });

  it.each([{ invite: "1" }, {}] as Query[])(
    "② 碼有效：邀請的文字、表單、會員說明、先試考（網址參數 %j）",
    async (query) => {
      m.cookie = "abcDEF012_-z";
      m.valid = true;
      const html = await render(query);
      for (const text of [
        login.invite.title,
        login.invite.description,
        login.invite.member,
        login.invite.trial,
        login.sendCode,
      ])
        expect(html).toContain(text);
      expect(html).toContain('href="/exam/full-01"');
      expect(html).not.toContain(login.invite.invalid);
      // 不帶邀請人的任何資訊，也不把碼放進頁面
      expect(html).not.toContain("inviter-id");
      expect(html).not.toContain("inviter@x.test");
      expect(html).not.toContain("abcDEF012_-z");
    },
  );

  it("② 沒有公開考卷時，先試考連到考卷清單", async () => {
    m.cookie = "abcDEF012_-z";
    m.valid = true;
    m.trial = null;
    expect(await render()).toContain('href="/exam"');
  });

  it.each([["碼無效", "abcDEF012_-z"] as const, ["沒有 cookie", null] as const])(
    "③ 從邀請連結來但%s：說連結無效、仍可註冊，不承諾多送",
    async (_why, cookie) => {
      m.cookie = cookie;
      const html = await render({ invite: "1" });
      expect(html).toContain(login.invite.invalid);
      expect(html).toContain(login.title);
      expect(html).toContain(login.sendCode);
      expect(html).not.toContain(login.invite.description);
      expect(html).not.toContain(login.invite.trial);
    },
  );

  it("④ 其他：原本的登入頁（碼無效但不是從連結來的也一樣）", async () => {
    for (const cookie of [null, "abcDEF012_-z"]) {
      m.cookie = cookie;
      const html = await render();
      expect(html).toContain(login.description);
      expect(html).not.toContain(login.invite.invalid);
      expect(html).not.toContain(login.invite.title);
    }
  });
});

describe("登入頁：邀請＋用 Google 繼續（#354、#386）", () => {
  beforeEach(() => {
    m.google = true;
  });
  /** 這些文字都在，而且由上到下是這個順序 */
  const expectOrder = (html: string, texts: string[]) => {
    const at = texts.map((s) => html.indexOf(s));
    expect(at.every((i) => i >= 0)).toBe(true);
    expect(at).toEqual([...at].sort((a, b) => a - b));
  };

  it("碼有效：邀請說明（提到 Google）→ Google 按鈕 → email → 會員說明 → 先試考", async () => {
    m.cookie = "abcDEF012_-z";
    m.valid = true;
    const html = await render({ invite: "1" });
    expectOrder(html, [
      login.invite.title,
      login.invite.descriptionWithGoogle,
      `${login.google}</button>`,
      'type="email"',
      `${login.sendCode}</button>`,
      login.invite.member,
      login.invite.trial,
    ]);
    expect(html).not.toContain(login.invite.description);
  });

  it("碼無效：連結無效的提示在 Google 按鈕上面，文字是一般登入頁", async () => {
    const html = await render({ invite: "1" });
    expectOrder(html, [
      login.descriptionWithGoogle,
      login.invite.invalid,
      `${login.google}</button>`,
    ]);
    expect(html).not.toContain(login.invite.descriptionWithGoogle);
  });

  it("Google 沒登入成功回來（網址沒有 invite=1）：照樣是邀請頁，加上錯誤訊息", async () => {
    m.cookie = "abcDEF012_-z";
    m.valid = true;
    const html = await render({ error: "googleFailed" });
    expectOrder(html, [
      login.invite.title,
      messages.errors.login.googleFailed,
      `${login.google}</button>`,
    ]);
  });
});

describe("登入頁：網址參數誰都能改", () => {
  it("不認得的錯誤代碼應該忽略，不拿去組文字", async () => {
    m.google = true;
    const normal = await render();
    expect(await render({ error: "googleFailed" })).not.toBe(normal);
    for (const error of ["signupsFull", "toString", "<b>x</b>"])
      expect(await render({ error })).toBe(normal);
  });

  it("站外的去處應該忽略：已登入的人留在站內，表單也不帶", async () => {
    for (const redirect of ["https://evil.example", "//evil.example"]) {
      m.account = null;
      expect(await render({ redirect })).not.toContain("evil.example");
      m.account = { id: "a1" };
      await expect(render({ redirect })).rejects.toThrow(/^REDIRECT \/zh-TW\/admin$/);
    }
  });
});

describe("登入頁查碼出錯（#354）", () => {
  it.each([{ invite: "1" }, {}] as Query[])(
    "應該照一般登入頁顯示、不說連結無效，log 沒有碼，cookie 留著（網址參數 %j）",
    async (query) => {
      const log = vi.spyOn(console, "error").mockImplementation(() => {});
      m.cookie = "abcDEF012_-z";
      m.lookupError = new Error(`Failed query: select …\nparams: ${m.cookie}`);
      const html = await render(query);
      expect(html).toContain(login.title);
      expect(html).toContain(login.description);
      expect(html).toContain(login.sendCode);
      expect(html).not.toContain(login.invite.title);
      expect(html).not.toContain(login.invite.invalid);
      expect(log).toHaveBeenCalledTimes(1);
      expect(log.mock.calls.flat().join(" ")).not.toContain(m.cookie);
      expect(m.cookieChanged).not.toHaveBeenCalled();
    },
  );
});

describe("登入頁的中繼資料", () => {
  const meta = (query: Query) =>
    generateMetadata({ searchParams: Promise.resolve(query) });

  it("應該在 invite=1 時用邀請標題（預覽沒有 cookie），一律不收錄", async () => {
    expect(await meta({ invite: "1" })).toEqual({
      title: "login.invite.title",
      robots: { index: false },
    });
    expect(await meta({})).toEqual({ title: "login.title", robots: { index: false } });
  });
});
