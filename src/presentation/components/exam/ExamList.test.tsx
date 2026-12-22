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
    { section: 3, title: "Essay plan" },
    { section: 4, title: "Urban bees" },
  ],
  mine: null,
  source: null,
};

function render(
  exams: AvailableExam[],
  newSetIds: string[] = [],
  locale: "zh-TW" | "en" = "zh-TW",
) {
  return renderToString(
    <NextIntlClientProvider
      locale={locale}
      messages={locale === "en" ? en : messages}
      timeZone="UTC"
    >
      <ExamList exams={exams} newSetIds={newSetIds} />
    </NextIntlClientProvider>,
  );
}

/** 標籤（emoji＋文字）的 class 和 emoji；找不到是 null */
function tagOf(html: string, text: string) {
  const m = html.match(
    new RegExp(
      `<span class="([^"]*)"><span aria-hidden="true">([^<]+)</span><span>${text}</span>`,
    ),
  );
  return m && { classes: m[1].split(" "), emoji: m[2] };
}
const TAG = 'aria-hidden="true"';

describe("ExamList 卡片（#388）", () => {
  it("應該把題數放在標題下面自己一行、灰色小字", () => {
    const zh = render([full]);
    expect(zh).toMatch(
      /C18T1<\/span><\/span><span class="[^"]*\bblock text-sm text-muted-foreground">完整考卷・4 段 40 題</,
    );
    expect(render([full], [], "en")).toContain(">Full test · 4 sections, 40 questions<");
  });

  it("應該讓單段考卷寫 Section 1", () => {
    expect(render([{ ...full, sections: [], questionCount: 10 }])).toContain(
      ">Section 1・10 題<",
    );
  });

  it("應該不列各段標題", () => {
    const html = render([full]);
    for (const s of full.sections) expect(html).not.toContain(s.title);
  });

  it("應該讓標題放大，很長、沒空格也會斷行，不撐出水平捲軸", () => {
    const cls = render([full])
      .match(/<span class="([^"]*)">C18T1</)?.[1]
      .split(" ");
    expect(cls).toEqual(expect.arrayContaining(["text-lg", "min-w-0", "wrap-anywhere"]));
  });

  it("應該照舊寫考過幾次、最高分", () => {
    const mine = { count: 2, bestScore: 35, total: 40, bestBand: 8 };
    expect(render([{ ...full, mine }])).toContain("考過 2 次・最高 8.0 級分（35 / 40）");
    expect(render([{ ...full, mine: { ...mine, bestBand: null } }])).toContain(
      "考過 2 次・最高 35 / 40",
    );
  });
});

describe("ExamList「新」標籤", () => {
  it("應該只在新考卷上標「新」", () => {
    const html = render([full, { ...full, setId: "s2", title: "C18T2" }], ["s2"]);
    const [first, second] = html.split("C18T2");
    expect(first).not.toContain(">新</span>");
    expect(second).toContain(">新</span>");
  });

  it("應該跟出處同一列、排在右邊，在標題前面", () => {
    const html = render([{ ...full, source: "weekly" }], ["s1"]);
    expect(html).toMatch(
      /<span class="[^"]*\bflex\b[^"]*\bjustify-between\b[^"]*"><span [^>]*><span aria-hidden="true">📅<\/span><span>每週送<\/span><\/span><span [^>]*>新<\/span><\/span>.*C18T1/,
    );
    // 有標籤時，標題那一列不再重複標「新」
    expect(html.split(">新</span>")).toHaveLength(2);
  });
});

describe("ExamList 的出處（#385、#388）", () => {
  it.each(HOLDING_SOURCES)(
    "應該在標題前面標 %s 的 emoji 和文字，跟著語言，emoji 不給螢幕報讀念",
    (source) => {
      const exam = { ...full, source };
      const zhText = messages.examSet.holdingSource[source];
      const html = render([exam]);
      expect(tagOf(html, zhText)?.emoji).toMatch(/\p{Extended_Pictographic}/u);
      expect(html.indexOf(zhText)).toBeLessThan(html.indexOf("C18T1"));
      expect(
        tagOf(render([exam], [], "en"), en.examSet.holdingSource[source]),
      ).not.toBeNull();
    },
  );

  it.each([
    ["signup", "🎁", "bg-primary-soft"],
    ["weekly", "📅", "bg-primary-soft"],
    ["invited", "💌", "bg-primary-soft"],
    ["invite", "🤝", "bg-primary-soft"],
    ["perfect", "⭐", "bg-highlight"],
    ["trial", "✍️", "bg-accent-soft"],
    ["legacy", "📄", "bg-muted"],
  ] as const)("應該讓 %s 用定案的 emoji 和底色", (source, emoji, color) => {
    const tag = tagOf(
      render([{ ...full, source }]),
      messages.examSet.holdingSource[source],
    );
    expect(tag?.emoji).toBe(emoji);
    expect(tag?.classes).toContain(color);
    // 只有滿分送加粗，比其他醒目
    expect(tag?.classes.includes("font-semibold")).toBe(source === "perfect");
  });

  it("應該在「新」沒了之後出處還在", () => {
    const html = render([{ ...full, source: "weekly" }]);
    expect(html).not.toContain(">新</span>");
    expect(tagOf(html, "每週送")).not.toBeNull();
  });

  it("應該在公開考卷沒有出處時標灰色的「公開」，有出處時只標出處", () => {
    const pub: AvailableExam = { ...full, access: "public" };
    const html = render([pub]);
    expect(tagOf(html, "公開")).toMatchObject({ emoji: "🌐" });
    expect(tagOf(html, "公開")?.classes).toContain("bg-muted");
    expect(html.indexOf("公開")).toBeLessThan(html.indexOf("C18T1"));
    expect(html.split(TAG)).toHaveLength(2);

    const owned = render([{ ...pub, source: "trial" }]);
    expect(tagOf(owned, "試考帶入")).not.toBeNull();
    expect(owned).not.toContain("公開");
  });

  it("應該在沒有出處、也不是公開時沒有標籤，不留空白列，「新」跟標題同一列", () => {
    expect(render([full])).toMatch(
      /<a [^>]*><span class="[^"]*"><span class="[^"]*">C18T1<\/span><\/span>/,
    );
    const html = render([full], ["s1"]);
    expect(html).not.toContain(TAG);
    expect(html).toMatch(/<a [^>]*><span [^>]*><span [^>]*>C18T1<\/span>.*>新<\/span>/);
  });
});
