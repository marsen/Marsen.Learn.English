import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import en from "../../../messages/en.json";
import zh from "../../../messages/zh-TW.json";
import type { LoginFormState } from "./formStates";

/** 伺服器端 render 只看得到第一次的畫面，所以直接給「送出 email 之後」的狀態 */
const m = vi.hoisted(() => ({ sent: {} as object }));
vi.mock("react", async (original) => ({
  ...(await original<typeof import("react")>()),
  useActionState: () => [m.sent, () => {}, false],
}));

import { LoginForm, type GoogleLogin } from "./LoginForm";

const noop = async () => ({});
const google: GoogleLogin = { start: async () => {} };

function render(
  props: { google?: GoogleLogin; redirectTo?: string } = {},
  locale: "zh-TW" | "en" = "zh-TW",
) {
  const html = renderToString(
    <NextIntlClientProvider
      locale={locale}
      messages={locale === "en" ? en : zh}
      timeZone="UTC"
    >
      <LoginForm requestCode={noop} verifyCode={noop} {...props} />
    </NextIntlClientProvider>,
  );
  return html.replaceAll("&quot;", '"').replaceAll("&#x27;", "'");
}
const sent = (state: LoginFormState) => (m.sent = state);
/** 按鈕的 class（依文字找） */
const buttonOf = (html: string, text: string) =>
  html.split("<button").find((b) => b.includes(`${text}</button>`));

beforeEach(() => sent({}));

describe("LoginForm：用 Google 繼續（#386）", () => {
  it.each([
    ["zh-TW", "用 Google 繼續", "或", "寄登入碼"],
    ["en", "Continue with Google", "or", "Send code"],
  ] as const)("%s：順序是 Google → 或 → email", (locale, label, or, sendCode) => {
    const html = render({ google }, locale);
    const order = [
      `${label}</button>`,
      `</span>${or}<span`,
      'type="email"',
      `${sendCode}</button>`,
    ].map((s) => html.indexOf(s));
    expect(order.every((i) => i >= 0)).toBe(true);
    expect(order).toEqual([...order].sort((a, b) => a - b));
  });

  it("Google 按鈕全寬、手機至少 44px、用品牌樣式；寄碼按鈕改次要樣式", () => {
    const html = render({ google });
    const button = buttonOf(html, zh.login.google);
    expect(button).toContain("w-full");
    expect(button).toContain("max-md:min-h-11");
    expect(button).toContain("ring-google-border");
    expect(button).toMatch(/<img alt=""[^>]*google-g/);
    expect(buttonOf(html, zh.login.sendCode)).not.toContain("bg-primary");
  });

  it("沒有 google 時沒有按鈕和「或」，寄碼按鈕維持主要樣式", () => {
    const html = render();
    expect(html).not.toContain("Google");
    expect(html).not.toContain(`>${zh.login.or}<`);
    expect(buttonOf(html, zh.login.sendCode)).toContain("bg-primary");
  });

  it("兩個表單並排、不巢狀，Google 的表單帶著要回去的頁面", () => {
    const html = render({ google, redirectTo: "/exam/result/a1" });
    const forms = html.split("<form").slice(1);
    expect(forms).toHaveLength(2);
    expect(forms[0]).toContain("</form>");
    expect(forms[0]).toContain('name="redirect" value="/exam/result/a1"');
  });

  it.each(["googleFailed", "googleEmailUnverified"] as const)(
    "從 Google 回來沒成功（%s）：訊息在按鈕上面",
    (code) => {
      const html = render({ google: { ...google, error: { code } } });
      const at = html.indexOf(zh.errors.login[code]);
      expect(at).toBeGreaterThan(0);
      expect(at).toBeLessThan(html.indexOf(zh.login.google + "</button>"));
    },
  );

  it("之後送 email 又出錯時，只顯示最新的那個錯誤", () => {
    sent({ error: { code: "invalidEmail" } });
    const html = render({ google: { ...google, error: { code: "googleFailed" } } });
    expect(html).toContain(zh.errors.login.invalidEmail);
    expect(html).not.toContain(zh.errors.login.googleFailed);
  });

  it("輸入登入碼的第二步沒有 Google 按鈕", () => {
    sent({ sentTo: "a@x.test", sentAt: 1 });
    // 第一次 render 就在第二步
    const html = render({ google });
    expect(html).toContain('name="code"');
    expect(html).not.toContain(zh.login.google);
  });
});

describe("LoginForm：隱私權政策連結（#392）", () => {
  it("輸入 email 的第一步有，輸入登入碼的第二步沒有", () => {
    expect(render()).toContain('href="/privacy"');
    sent({ sentTo: "a@x.test", sentAt: 1 });
    expect(render()).not.toContain('href="/privacy"');
  });
});

describe("LoginForm：email 註冊滿了", () => {
  it("有 Google 按鈕：請他改用 Google", () => {
    sent({ error: { code: "signupsFull" } });
    expect(render({ google })).toContain(zh.login.signupsFullWithGoogle);
    expect(render({ google }, "en")).toContain(en.login.signupsFullWithGoogle);
  });

  it("沒有 Google 按鈕：維持原本的訊息", () => {
    sent({ error: { code: "signupsFull" } });
    expect(render()).toContain(zh.errors.login.signupsFull);
  });

  it("第二步（重寄時滿了）：維持原本的訊息，那裡沒有 Google 按鈕", () => {
    sent({ sentTo: "a@x.test", sentAt: 1, error: { code: "signupsFull" } });
    const html = render({ google });
    expect(html).toContain(zh.errors.login.signupsFull);
    expect(html).not.toContain(zh.login.signupsFullWithGoogle);
  });
});
