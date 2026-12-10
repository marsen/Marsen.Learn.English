import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../messages/en.json";
import { ExamRunner } from "./ExamRunner";

function render() {
  return renderToString(
    <NextIntlClientProvider locale="en" messages={messages} timeZone="Asia/Taipei">
      <ExamRunner
        setId="s1"
        title="Cambridge 18 Test 1"
        canStart
        overview={{ minutes: 30, questions: 40, sections: 4 }}
        audioUrl="/exam/s1/audio"
        start={async () => ({ ok: false, reason: "not_available" })}
        submit={async () => ({ ok: false, reason: "not_found" })}
      />
    </NextIntlClientProvider>,
  );
}

describe("ExamRunner 考試說明頁", () => {
  it("應該在最上面顯示考卷名稱", () => {
    expect(render()).toMatch(/<h1[^>]*>Cambridge 18 Test 1<\/h1>/);
  });

  it("應該讓「開始考試」在手機全寬、至少 44px，電腦照舊靠左", () => {
    const html = render();
    const cls =
      html.match(
        new RegExp(`<button type="button" class="([^"]*)">${messages.exam.start}`),
      )?.[1] ?? "";
    expect(cls.split(" ")).toEqual(
      expect.arrayContaining([
        "justify-self-stretch",
        "md:justify-self-start",
        "max-md:min-h-11",
      ]),
    );
  });
});
