import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import zh from "../../../../messages/zh-TW.json";
import en from "../../../../messages/en.json";
import { ExamUnavailable } from "./ExamUnavailable";

function render(unlisted: boolean, locale: "zh-TW" | "en" = "en") {
  return renderToString(
    <NextIntlClientProvider
      locale={locale}
      messages={locale === "en" ? en : zh}
      timeZone="UTC"
    >
      <ExamUnavailable unlisted={unlisted} />
    </NextIntlClientProvider>,
  );
}

const text = (html: string) => html.replace(/<[^>]+>/g, "").replace(/&#x27;/g, "'");

describe("ExamUnavailable 考卷不能考", () => {
  it("下架（老師、管理員）：明講下架，有回考卷清單和去題組清單的按鈕", () => {
    const html = render(true);
    expect(text(html)).toContain("This exam isn't available");
    expect(text(html)).toContain("unlisted");
    expect(html).toMatch(/href="[^"]*\/exam"/);
    expect(html).toMatch(/href="[^"]*\/admin\/sets"/);
    expect(text(html)).not.toContain("Something went wrong");
  });

  it("其他情況：只說不能考，不提下架、沒有題組清單的按鈕", () => {
    const html = render(false);
    expect(text(html)).toContain("This exam isn't available");
    expect(text(html)).not.toContain("unlisted");
    expect(html).toMatch(/href="[^"]*\/exam"/);
    expect(html).not.toContain("/admin/sets");
  });

  it("跟網站語言走（中文）", () => {
    expect(text(render(true, "zh-TW"))).toContain("這份考卷已下架");
  });
});
