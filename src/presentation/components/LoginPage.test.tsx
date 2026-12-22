import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../messages/zh-TW.json";
import type { GoogleLogin } from "./LoginForm";
import { LoginPage, type LoginInvite } from "./LoginPage";

function render(google?: GoogleLogin, invite?: LoginInvite) {
  return renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
      <LoginPage
        requestCode={async () => ({})}
        verifyCode={async () => ({})}
        google={google}
        invite={invite}
      />
    </NextIntlClientProvider>,
  );
}

describe("登入頁", () => {
  it("電腦左上角有回首頁連結，手機藏起來（手機用頂列的品牌回首頁）", () => {
    const html = render();
    const link = html.match(/<a[^>]*>← (?:<!-- -->)?回首頁<\/a>/)?.[0];
    expect(link).toBeDefined();
    expect(link).toContain('href="/"');
    expect(link).toContain("max-md:hidden");
  });

  it("手機沒有卡片外框：外框只在電腦（md:）加上", () => {
    const html = render();
    const card = html.match(/<div class="([^"]*max-w-sm[^"]*)"/)?.[1] ?? "";
    expect(card.split(" ")).not.toContain("border");
    expect(card).toContain("md:border");
  });

  it("手機輸入框和送出鈕至少 44px 高", () => {
    const html = render();
    expect(html).toMatch(/<input[^>]*id="[^"]*email"[^>]*class="[^"]*py-3 [^"]*md:py-2/);
    expect(html).toMatch(/<button type="submit"[^>]*class="[^"]*max-md:min-h-11/);
  });

  it("說明文字：有 Google 按鈕才提到 Google（#386）", () => {
    expect(render()).toContain(messages.login.description);
    const html = render({ start: async () => {} });
    expect(html).toContain(messages.login.descriptionWithGoogle);
    expect(html).not.toContain(messages.login.description);
  });

  it.each([
    ["一般", undefined, undefined],
    ["有 Google 按鈕", { start: async () => {} }, undefined],
    ["從邀請連結來", undefined, { status: "valid", trialHref: "/exam" }],
  ] as [string, GoogleLogin | undefined, LoginInvite | undefined][])(
    "%s：有隱私權政策連結，開新分頁，手機至少 44px 高（#392）",
    (_, google, invite) => {
      const link = render(google, invite).match(/<a href="\/privacy"[^>]*>/)?.[0];
      expect(link).toContain('target="_blank"');
      expect(link).toContain("max-md:min-h-11");
    },
  );
});
