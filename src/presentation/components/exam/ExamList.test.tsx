import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../messages/zh-TW.json";
import en from "../../../../messages/en.json";
import { HOLDING_SOURCES } from "@/domain/collection/holding";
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
  source: null,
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

describe("ExamList 的出處（#385）", () => {
  const draw = (exams: AvailableExam[], newSetIds: string[], locale = "zh-TW") =>
    renderToString(
      <NextIntlClientProvider
        locale={locale}
        messages={locale === "en" ? en : messages}
        timeZone="UTC"
      >
        <ExamList exams={exams} newSetIds={newSetIds} />
      </NextIntlClientProvider>,
    );

  it.each(HOLDING_SOURCES)("應該寫出 %s 的出處，跟著語言", (source) => {
    const exam = { ...full, source };
    expect(draw([exam], [])).toContain(`>${messages.examSet.holdingSource[source]}<`);
    expect(draw([exam], [], "en")).toContain(`>${en.examSet.holdingSource[source]}<`);
  });

  it("應該在標「新」時同時看得到出處，「新」沒了出處還在", () => {
    const exam: AvailableExam = { ...full, source: "weekly" };
    const fresh = draw([exam], ["s1"]);
    expect(fresh).toContain(">新</span>");
    expect(fresh).toContain(">每週送</span>");
    const opened = draw([exam], []);
    expect(opened).not.toContain(">新</span>");
    expect(opened).toContain(">每週送</span>");
  });

  it("應該在公開考卷有擁有時，出處和「公開」都顯示；沒擁有只顯示「公開」", () => {
    const pub: AvailableExam = { ...full, access: "public" };
    const owned = draw([{ ...pub, source: "trial" }], []);
    expect(owned).toContain(">試考帶入</span>");
    expect(owned).toContain(">公開</span>");
    const notOwned = draw([pub], []);
    expect(notOwned).toContain(">公開</span>");
    for (const text of Object.values(messages.examSet.holdingSource))
      expect(notOwned).not.toContain(text);
  });
});
