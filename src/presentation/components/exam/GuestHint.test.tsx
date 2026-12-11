import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import zh from "../../../../messages/zh-TW.json";
import en from "../../../../messages/en.json";
import { GuestHint } from "./GuestHint";

function render(locale: "zh-TW" | "en") {
  return renderToString(
    <NextIntlClientProvider
      locale={locale}
      messages={locale === "en" ? en : zh}
      timeZone="Asia/Taipei"
    >
      <GuestHint />
    </NextIntlClientProvider>,
  );
}

const text = (html: string) => html.replace(/<[^>]+>/g, "");

describe("GuestHint（/exam 路人提示）", () => {
  it("中文：應該顯示「註冊考更多」，註冊連到登入頁，ⓘ 裡是免費考卷的說明", () => {
    const html = render("zh-TW");
    expect(html).toMatch(/<a href="\/login"[^>]*>註冊<\/a>考更多/);
    expect(html).toContain('aria-label="說明"');
    expect(text(html)).toContain("這些是免費考卷。註冊或登入後可以考更多，並看正解。");
  });

  it("英文：應該顯示「Sign up for more tests」，ⓘ 裡是英文說明", () => {
    const html = render("en");
    expect(html).toMatch(/<a href="\/login"[^>]*>Sign up<\/a> for more tests/);
    expect(html).toContain('aria-label="More info"');
    expect(text(html)).toContain(
      "These tests are free. Sign up or log in to take more tests and see the answers.",
    );
  });
});
