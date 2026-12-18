import { describe, it, expect } from "vitest";
import {
  averageBand,
  estimatedBand,
  fullExamGradeOf,
  isFullExamPaper,
  isPerfectFullExam,
  questionNumberOf,
  sectionRangesOf,
  sectionTitlesOf,
  sectionScores,
} from "./fullExam";

const paper = {
  sections: [
    { ielts_section: 1, first_question: 1, last_question: 10, blocks: [] },
    { ielts_section: 4, first_question: 31, last_question: 40, blocks: [] },
  ],
};

describe("完整考卷", () => {
  it("題目卷有 sections 才是完整考卷", () => {
    expect(isFullExamPaper(paper)).toBe(true);
    expect(isFullExamPaper({ type: "form_table", rows: [] })).toBe(false);
  });

  it("完整考卷全對才算 isPerfectFullExam；差一題、單段考卷、沒有題目都不算（#381）", () => {
    expect(isPerfectFullExam(paper, { score: 40, total: 40 })).toBe(true);
    expect(isPerfectFullExam(paper, { score: 39, total: 40 })).toBe(false);
    expect(isPerfectFullExam(paper, { score: 0, total: 0 })).toBe(false);
    expect(
      isPerfectFullExam({ type: "form_table", rows: [] }, { score: 10, total: 10 }),
    ).toBe(false);
  });

  it("讀出各段的題號範圍；2.x 是空的", () => {
    expect(sectionRangesOf(paper)).toEqual([
      { section: 1, first: 1, last: 10 },
      { section: 4, first: 31, last: 40 },
    ]);
    expect(sectionRangesOf({ rows: [] })).toEqual([]);
  });

  it("題號 q31 是 31，認不得是 null", () => {
    expect(questionNumberOf("q31")).toBe(31);
    expect(questionNumberOf("q01")).toBe(1);
    expect(questionNumberOf("x1")).toBeNull();
  });

  it("各段答對幾題照題號分段（題號不連續也對）", () => {
    const results = [
      { questionId: "q01", correct: true },
      { questionId: "q02", correct: false },
      { questionId: "q31", correct: true },
      { questionId: "q40", correct: true },
    ];
    expect(sectionScores(sectionRangesOf(paper), results)).toEqual([
      { section: 1, correct: 1, total: 2 },
      { section: 4, correct: 2, total: 2 },
    ]);
  });
});

describe("estimatedBand", () => {
  it("照換算表：40 題的錨點", () => {
    expect(estimatedBand(40, 40)).toBe(9);
    expect(estimatedBand(39, 40)).toBe(9);
    expect(estimatedBand(38, 40)).toBe(8.5);
    expect(estimatedBand(35, 40)).toBe(8);
    expect(estimatedBand(30, 40)).toBe(7);
    expect(estimatedBand(29, 40)).toBe(6.5);
    expect(estimatedBand(23, 40)).toBe(6);
    expect(estimatedBand(16, 40)).toBe(5);
    expect(estimatedBand(15, 40)).toBe(4.5);
    expect(estimatedBand(1, 40)).toBe(1);
    expect(estimatedBand(0, 40)).toBe(0);
  });

  it("不是 40 題的考卷不換算", () => {
    expect(estimatedBand(10, 10)).toBeNull();
    expect(estimatedBand(18, 20)).toBeNull();
  });
});

describe("sectionTitlesOf", () => {
  it("應該照段的順序讀出各段標題", () => {
    expect(
      sectionTitlesOf({
        sections: [
          { ielts_section: 2, title: "Museum tour" },
          { ielts_section: 1, title: "Hotel booking" },
        ],
      }),
    ).toEqual([
      { section: 1, title: "Hotel booking" },
      { section: 2, title: "Museum tour" },
    ]);
  });

  it("應該在單段考卷回傳空陣列、跳過缺標題的段", () => {
    expect(sectionTitlesOf({ type: "form_table", rows: [] })).toEqual([]);
    expect(sectionTitlesOf({ sections: [{ ielts_section: 1 }] })).toEqual([]);
  });
});

describe("一次作答的完整考卷成績（#337）", () => {
  const full = {
    sections: [1, 2, 3, 4].map((n) => ({
      ielts_section: n,
      first_question: (n - 1) * 10 + 1,
      last_question: n * 10,
      blocks: [],
    })),
  };
  const answered = (count: number, correct: number) =>
    Array.from({ length: count }, (_, i) => ({
      questionId: `q${String(i + 1).padStart(2, "0")}`,
      correct: i < correct,
    }));

  it("完整考卷四段都有作答：分段、換算級分", () => {
    const g = fullExamGradeOf(full, { score: 30, total: 40, results: answered(40, 30) });
    expect(g.band).toBe(7);
    expect(g.sections.map((s) => s.correct)).toEqual([10, 10, 10, 0]);
  });

  it("單段、題組已刪、舊的部分作答：沒有級分", () => {
    const r = { score: 7, total: 10, results: answered(10, 7) };
    expect(fullExamGradeOf({ type: "form_table" }, r)).toEqual({
      sections: [],
      band: null,
    });
    expect(fullExamGradeOf(null, r)).toEqual({ sections: [], band: null });
    expect(fullExamGradeOf(full, r)).toEqual({ sections: [], band: null });
  });
});

describe("平均級分（#337）", () => {
  it("照雅思總分的進位取到 0.5", () => {
    expect(averageBand([6, 6.5])).toBe(6.5); // 6.25 → 6.5
    expect(averageBand([6, 6, 6.5])).toBe(6); // 6.17 → 6
    expect(averageBand([6.5, 7])).toBe(7); // 6.75 → 7
    expect(averageBand([5, 7, 6])).toBe(6);
  });

  it("沒有級分是 null", () => {
    expect(averageBand([])).toBeNull();
  });
});
