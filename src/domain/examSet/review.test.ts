import { describe, it, expect } from "vitest";
import {
  aiNoteRef,
  cleanVerdicts,
  decisionFrom,
  missingVerdicts,
  cleanAiActions,
  cleanNote,
  cleanNotes,
  reviewProblems,
  sectionOfTarget,
  sectionsOf,
  sectionTarget,
  statusAfter,
  timeMark,
  MAX_NOTE_LENGTH,
} from "./review";

const allOk = [
  { target: null, ok: true },
  { target: "q01", ok: true },
  { target: "q02", ok: true },
];
const base = {
  verdicts: allOk,
  comment: null,
  notes: [],
  aiActions: [],
  knownQuestionIds: ["q01", "q02"],
  knownSections: [1, 2],
  knownAiRefs: ["warning:w01", "finding:0"],
};

describe("reviewProblems", () => {
  it("應該接受每一項都判了、沒有任何意見的審稿", () => {
    expect(reviewProblems(base)).toEqual([]);
  });

  it("應該接受每題的、整套的意見與對 AI 意見的處理", () => {
    expect(
      reviewProblems({
        ...base,
        notes: [
          { target: "q01", text: "太快" },
          { target: null, text: "[01:23] 整段太快" },
        ],
        aiActions: [
          { ref: "warning:w01", action: "deleted", text: null },
          { ref: "finding:0", action: "edited", text: "改成這樣" },
        ],
      }),
    ).toEqual([]);
  });

  it("應該要求每一題和整套都判過，報出還差幾項", () => {
    expect(reviewProblems({ ...base, verdicts: [{ target: "q01", ok: false }] })).toEqual(
      [{ code: "verdictMissing", count: 2 }],
    );
  });

  it("應該擋下判了不存在的題目", () => {
    expect(
      reviewProblems({ ...base, verdicts: [...allOk, { target: "q99", ok: true }] }),
    ).toEqual([{ code: "unknownQuestion", questionId: "q99" }]);
  });

  it("應該擋下不存在的小題與不存在的 AI 意見", () => {
    expect(
      reviewProblems({
        ...base,
        notes: [{ target: "q99", text: "x" }],
        aiActions: [{ ref: "warning:w99", action: "deleted", text: null }],
      }),
    ).toEqual([
      { code: "unknownQuestion", questionId: "q99" },
      { code: "unknownAiNote" },
    ]);
  });

  it("應該擋下改寫成空白的 AI 意見", () => {
    expect(
      reviewProblems({
        ...base,
        aiActions: [{ ref: "finding:0", action: "edited", text: null }],
      }),
    ).toEqual([{ code: "editedAiNoteEmpty" }]);
  });

  it("應該擋下太長的整體意見與意見，同一種只報一次", () => {
    const long = "字".repeat(MAX_NOTE_LENGTH + 1);
    expect(
      reviewProblems({
        ...base,
        comment: long,
        notes: [
          { target: "q01", text: long },
          { target: null, text: long },
        ],
        aiActions: [{ ref: "finding:0", action: "edited", text: long }],
      }),
    ).toEqual([
      { code: "commentTooLong", max: MAX_NOTE_LENGTH },
      { code: "noteTooLong", max: MAX_NOTE_LENGTH },
    ]);
  });
});

describe("整段意見的 target", () => {
  it("應該讓段號和 target 互轉", () => {
    for (const n of [1, 2, 3, 4]) expect(sectionOfTarget(sectionTarget(n))).toBe(n);
    expect(sectionTarget(1)).toBe("s1");
  });

  it("應該不把題號、整套當成段", () => {
    for (const t of ["q01", null, "set", "s", "s0", "s1-t12"])
      expect(sectionOfTarget(t)).toBeNull();
  });

  it("應該在題號本身就叫 s1 時算題號", () => {
    expect(sectionOfTarget("s1", ["s1"])).toBeNull();
    expect(sectionOfTarget("s2", ["s1"])).toBe(2);
  });

  it("應該列出不重複、照順序的段；單段考卷沒有段", () => {
    expect(
      sectionsOf([{ ieltsSection: 2 }, { ieltsSection: 1 }, { ieltsSection: 2 }]),
    ).toEqual([1, 2]);
    expect(sectionsOf([{ ieltsSection: null }])).toEqual([]);
  });
});

describe("reviewProblems：整段意見", () => {
  const note = (target: string, text = "x") =>
    reviewProblems({ ...base, notes: [{ target, text }] });

  it("應該接受認得的段，擋下不認得的段", () => {
    expect(note("s2")).toEqual([]);
    expect(note("s9")).toEqual([{ code: "unknownQuestion", questionId: "s9" }]);
  });

  it("應該擋下單段考卷寫整段意見", () => {
    expect(
      reviewProblems({
        ...base,
        knownSections: [],
        notes: [{ target: "s1", text: "x" }],
      }),
    ).toEqual([{ code: "unknownQuestion", questionId: "s1" }]);
  });

  it("應該照樣擋下對整段的判定", () => {
    expect(
      reviewProblems({ ...base, verdicts: [...allOk, { target: "s1", ok: true }] }),
    ).toEqual([{ code: "unknownQuestion", questionId: "s1" }]);
  });

  it("應該擋下太長的整段意見", () => {
    expect(note("s1", "字".repeat(MAX_NOTE_LENGTH + 1))).toEqual([
      { code: "noteTooLong", max: MAX_NOTE_LENGTH },
    ]);
  });
});

describe("cleanNotes／cleanAiActions", () => {
  it("應該丟掉空白的意見", () => {
    expect(
      cleanNotes([
        { target: "q01", text: "  " },
        { target: null, text: " 好 " },
      ]),
    ).toEqual([{ target: null, text: "好" }]);
  });

  it("應該讓同一條 AI 意見只留最後一次處理", () => {
    expect(
      cleanAiActions([
        { ref: "finding:0", action: "edited", text: "a" },
        { ref: "finding:0", action: "deleted", text: "  " },
      ]),
    ).toEqual([{ ref: "finding:0", action: "deleted", text: null }]);
  });
});

describe("aiNoteRef", () => {
  it("應該用種類加編號當代號", () => {
    expect(aiNoteRef("warning", "w01")).toBe("warning:w01");
    expect(aiNoteRef("finding", 0)).toBe("finding:0");
  });
});

describe("cleanNote", () => {
  it("應該把空白當作沒寫", () => {
    expect(cleanNote("   ")).toBeNull();
    expect(cleanNote(undefined)).toBeNull();
    expect(cleanNote(" 好 ")).toBe("好");
  });
});

describe("statusAfter", () => {
  it("應該讓合格／不合格變成題組狀態", () => {
    expect(statusAfter("approved")).toBe("approved");
    expect(statusAfter("rejected")).toBe("rejected");
  });
});

describe("timeMark", () => {
  it("應該把秒數變成 [mm:ss]", () => {
    expect(timeMark(83.7)).toBe("[01:23]");
    expect(timeMark(0)).toBe("[00:00]");
  });
});

describe("decisionFrom／cleanVerdicts／missingVerdicts", () => {
  it("應該全部 OK 才合格，有一項有問題就不合格", () => {
    expect(decisionFrom(allOk)).toBe("approved");
    expect(decisionFrom([...allOk, { target: "q03", ok: false }])).toBe("rejected");
  });

  it("應該讓同一項只留最後一次判定", () => {
    expect(
      cleanVerdicts([
        { target: "q01", ok: true },
        { target: null, ok: true },
        { target: "q01", ok: false },
      ]),
    ).toEqual([
      { target: "q01", ok: false },
      { target: null, ok: true },
    ]);
  });

  it("應該列出還沒判的項目（整套是 null）", () => {
    expect(missingVerdicts([{ target: "q01", ok: true }], [null, "q01", "q02"])).toEqual([
      null,
      "q02",
    ]);
  });
});
