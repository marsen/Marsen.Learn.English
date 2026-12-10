import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../messages/zh-TW.json";
import type { AvailableExam } from "@/application/exam/examResult";
import { ExamList } from "./ExamList";

const full: AvailableExam = {
  setId: "s1",
  title: "C18T1",
  questionCount: 40,
  access: "members",
  totalSeconds: 1800,
  sections: [
    { section: 1, title: "Hotel booking" },
    { section: 2, title: "City tour" },
  ],
  mine: null,
};

function render(exams: AvailableExam[]) {
  return renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="Asia/Taipei">
      <ExamList exams={exams} />
    </NextIntlClientProvider>,
  );
}

describe("ExamList 手機版", () => {
  it("應該讓題數在手機另起一行，電腦接在標題後面", () => {
    const html = render([full]);
    const cls = html.match(/<span class="([^"]*)">完整考卷/)?.[1] ?? "";
    expect(cls.split(" ")).toEqual(
      expect.arrayContaining(["block", "md:inline", "md:ml-2"]),
    );
  });

  it("應該讓各段標題在手機一段一行，電腦用「・」串起來", () => {
    const html = render([full]);
    expect(html).toContain('<span class="block md:inline">S1 Hotel booking</span>');
    expect(html).toContain(
      '<span class="block md:inline"><span class="hidden md:inline">・</span>S2 City tour</span>',
    );
  });
});
