import { describe, expect, it } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import en from "../../../../messages/en.json";
import zh from "../../../../messages/zh-TW.json";
import { InviteCard } from "./InviteCard";

const URL = "https://listen.example/invite/abcDEF012_-z";

const render = (locale: "zh-TW" | "en", max = 5) =>
  renderToString(
    <NextIntlClientProvider
      locale={locale}
      messages={locale === "en" ? en : zh}
      timeZone="UTC"
    >
      <InviteCard url={URL} max={max} />
    </NextIntlClientProvider>,
  );

describe("邀請朋友區塊（#354）", () => {
  it("應該寫明最多可以拿幾份，份數照設定", () => {
    expect(render("zh-TW")).toContain("你最多可以拿 5 份。");
    expect(render("zh-TW", 3)).toContain("你最多可以拿 3 份。");
    expect(render("en")).toContain("You can earn up to 5 tests this way.");
  });

  it("應該把連結當文字顯示、不能點，而且不帶語言", () => {
    const html = render("en");
    expect(html).toContain(URL);
    expect(html).not.toContain("<a ");
  });

  it("應該有複製鈕；不知道能不能系統分享時不放分享鈕", () => {
    const html = render("zh-TW");
    expect(html).toContain("複製連結");
    expect(html).not.toContain("分享</button>");
  });
});
