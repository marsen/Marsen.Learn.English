import { describe, expect, it } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../messages/zh-TW.json";
import { toLandingDemoView } from "@/application/exam/landingDemo";
import landingDemo from "@/presentation/content/landingDemo.json";
import { LandingPage } from "./LandingPage";

function footer(feedbackHref?: string) {
  const html = renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
      <LandingPage
        examHref="/exam"
        loginHref="/login"
        demo={toLandingDemoView(landingDemo, "/a.mp3")}
        feedbackHref={feedbackHref}
      />
    </NextIntlClientProvider>,
  );
  return html.slice(html.indexOf("<footer"));
}

describe("首頁頁尾（#392）", () => {
  it.each([undefined, "https://forms.example/x"])(
    "應該有隱私權政策連結（意見回饋表單：%s）",
    (feedbackHref) => {
      const html = footer(feedbackHref);
      expect(html).toMatch(/<a href="\/privacy"[^>]*>隱私權政策<\/a>/);
      expect(html.includes(messages.common.feedback)).toBe(Boolean(feedbackHref));
    },
  );
});
