import { describe, it, expect, vi } from "vitest";
import { renderToString } from "react-dom/server";
import type {
  AttemptResultView,
  QuestionResultView,
} from "@/application/exam/examResult";

/** 「只看錯題」是 useState：測試裡直接決定它的值（node 環境沒辦法按按鈕） */
const mode = vi.hoisted(() => ({ wrongOnly: false }));
vi.mock("react", async (importOriginal) => {
  const react = await importOriginal<typeof import("react")>();
  return { ...react, useState: () => [mode.wrongOnly, () => {}] };
});
vi.mock("next-intl", () => ({
  useTranslations: () => (key: string, values?: Record<string, unknown>) =>
    values ? `${key}${JSON.stringify(values)}` : key,
}));

const { ExamResult } = await import("./ExamResult");

function q(number: number, correct: boolean, section: number | null): QuestionResultView {
  return {
    questionId: `q${number}`,
    number,
    given: "",
    expected: null,
    accepted: [],
    correct,
    prompt: null,
    section,
    evidence: null,
  };
}

const full: AttemptResultView = {
  attemptId: "a1",
  setId: "s1",
  title: "T",
  submittedAt: new Date("2026-12-01T00:00:00Z"),
  score: 2,
  total: 3,
  answerKeyVisible: false,
  results: [q(1, true, 1), q(2, false, 1), q(3, true, 2)],
  sections: [
    { section: 1, correct: 1, total: 2 },
    { section: 2, correct: 1, total: 1 },
  ],
  band: null,
};

function render(
  result: AttemptResultView,
  opts: { wrongOnly?: boolean; guest?: boolean } = {},
) {
  mode.wrongOnly = opts.wrongOnly ?? false;
  return renderToString(<ExamResult result={result} guest={opts.guest} />);
}

describe("ExamResult 跳段", () => {
  it("完整考卷：各段分數是連到該段的連結，段落有對應的錨點", () => {
    const html = render(full);
    expect(html).toMatch(/<nav[^>]*class="sticky top-\(--shell-top,0px\)/);
    expect(html).toContain('href="#section-1"');
    expect(html).toContain('href="#section-2"');
    expect(html).toMatch(/<section id="section-1" class="[^"]*scroll-mt-/);
  });

  it("單段考卷不顯示跳段", () => {
    const html = render({
      ...full,
      sections: [],
      results: full.results.map((r) => ({ ...r, section: null })),
    });
    expect(html).not.toContain("result.jumpToSection");
    expect(html).not.toContain("#section-");
  });
});

describe("ExamResult 只看錯題", () => {
  it("有錯題：顯示切換，寫出錯幾題；每段寫錯題數或這段全對", () => {
    const html = render(full);
    expect(html).toContain("result.showWrong{&quot;n&quot;:1}");
    expect(html).toContain("result.sectionWrong{&quot;n&quot;:1}");
    expect(html).toContain("result.sectionAllCorrect");
    expect(html.match(/<li/g)?.length).toBeGreaterThanOrEqual(3);
  });

  it("全部答對：不顯示切換", () => {
    const html = render({
      ...full,
      results: full.results.map((r) => ({ ...r, correct: true })),
    });
    expect(html).not.toContain("result.showWrong");
  });

  it("只看錯題：只列錯的題，全對的段留著標題寫這段全對", () => {
    const html = render(full, { wrongOnly: true });
    expect(html).toContain("result.questionNumber{&quot;n&quot;:2}");
    expect(html).not.toContain("result.questionNumber{&quot;n&quot;:1}");
    expect(html).not.toContain("result.questionNumber{&quot;n&quot;:3}");
    expect(html).toMatch(/<section id="section-2"[^>]*>.*result\.sectionAllCorrect/);
  });

  it("路人只看錯題：列表上方有一句連到頁尾註冊框的提示；會員沒有", () => {
    expect(render(full, { wrongOnly: true, guest: true })).toContain('href="#signup"');
    expect(render(full, { wrongOnly: true, guest: false })).not.toContain(
      'href="#signup"',
    );
    expect(render(full, { wrongOnly: false, guest: true })).not.toContain(
      'href="#signup"',
    );
  });
});
