import { describe, expect, it } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import en from "../../../../messages/en.json";
import zh from "../../../../messages/zh-TW.json";
import { InviteCard } from "./InviteCard";

const URL = "https://listen.example/invite/abcDEF012_-z";

const render = (locale: "zh-TW" | "en") =>
  renderToString(
    <NextIntlClientProvider
      locale={locale}
      messages={locale === "en" ? en : zh}
      timeZone="UTC"
    >
      <InviteCard url={URL} />
    </NextIntlClientProvider>,
  );

describe("邀請朋友區塊（#354）", () => {
  it("應該把說明收在標題旁、點了才展開", () => {
    const html = render("zh-TW");
    expect(html).toContain("邀朋友得獎勵");
    expect(html).toMatch(
      /<details[^>]*>[\s\S]*朋友用連結註冊，你們都能獲得獎勵[\s\S]*<\/details>/,
    );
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
