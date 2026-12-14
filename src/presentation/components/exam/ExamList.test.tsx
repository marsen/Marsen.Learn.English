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
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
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

  it("應該讓很長、沒空格的標題斷行，不撐出水平捲軸", () => {
    const html = render([full]);
    expect(html).toMatch(
      /<span class="[^"]*\bmin-w-0 wrap-anywhere\b[^"]*"><span class="block">C18T1/,
    );
  });

  it("應該在「新」「公開」都有時，手機疊成兩行、電腦排一行", () => {
    const html = render([full]);
    expect(html).toMatch(
      /class="flex shrink-0 flex-col items-end gap-1 empty:hidden md:flex-row"/,
    );
  });
});

describe("ExamList「新」標籤", () => {
  it("應該只在新考卷上標「新」", () => {
    const html = renderToString(
      <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
        <ExamList
          exams={[full, { ...full, setId: "s2", title: "C18T2" }]}
          newSetIds={["s2"]}
        />
      </NextIntlClientProvider>,
    );
    const [first, second] = html.split("C18T2");
    expect(first).not.toContain(">新</span>");
    expect(second).toContain(">新</span>");
  });
});
