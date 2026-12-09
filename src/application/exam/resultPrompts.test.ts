import { describe, it, expect } from "vitest";
import { resultPromptsOf } from "./resultPrompts";

const formPaper = {
  title: "Gym Membership",
  rows: [
    { label: "Joining fee", parts: [{ text: "Waived this month" }] },
    {
      label: "Address",
      section: "Personal details",
      inline: true,
      parts: [{ text: "Address:" }, { blank: "q01" }, { blank: "q02" }],
    },
    { label: "Town", section: "Personal details", parts: [{ blank: "q03" }] },
  ],
};

const fullPaper = {
  sections: [
    {
      ielts_section: 1,
      title: "Tour",
      first_question: 1,
      last_question: 1,
      blocks: [
        { type: "form", form: { rows: [{ label: "Town", parts: [{ blank: "q01" }] }] } },
      ],
    },
    {
      ielts_section: 2,
      title: "Volunteers",
      first_question: 11,
      last_question: 13,
      blocks: [
        {
          type: "choice",
          questions: [
            {
              question_id: "q11",
              stem: "New volunteers must",
              options: [
                { key: "A", text: "do a course." },
                { key: "B", text: "meet the coordinator." },
              ],
            },
          ],
        },
        {
          type: "matching",
          options: [
            { key: "A", text: "is new" },
            { key: "B", text: "has a waiting list" },
          ],
          items: [
            { question_id: "q12", text: "Gardening" },
            { question_id: "q13", text: "Cooking" },
          ],
        },
      ],
    },
  ],
};

describe("resultPromptsOf", () => {
  it("2.x 填空：每個空格對到它那一列，帶分區標題；同一列的空格共用那一列", () => {
    const m = resultPromptsOf(formPaper);
    expect(m.get("q01")).toEqual({
      section: null,
      prompt: {
        kind: "form",
        heading: "Personal details",
        label: null,
        parts: [
          { kind: "text", text: "Address:" },
          { kind: "blank", questionId: "q01", number: 1 },
          { kind: "blank", questionId: "q02", number: 2 },
        ],
      },
    });
    expect(m.get("q02")?.prompt).toEqual(m.get("q01")?.prompt);
  });

  it("那一列只有空格、沒有文字時，補上欄位名稱", () => {
    const p = resultPromptsOf(formPaper).get("q03")?.prompt;
    expect(p).toMatchObject({ kind: "form", label: "Town" });
  });

  it("完整考卷：單選帶題幹與選項、配對帶項目與整組選項，標出在第幾段", () => {
    const m = resultPromptsOf(fullPaper);
    expect(m.get("q01")).toMatchObject({
      section: 1,
      prompt: { kind: "form", label: "Town" },
    });
    expect(m.get("q11")).toEqual({
      section: 2,
      prompt: {
        kind: "choice",
        stem: "New volunteers must",
        options: [
          { key: "A", text: "do a course." },
          { key: "B", text: "meet the coordinator." },
        ],
      },
    });
    expect(m.get("q13")).toEqual({
      section: 2,
      prompt: {
        kind: "matching",
        text: "Cooking",
        options: [
          { key: "A", text: "is new" },
          { key: "B", text: "has a waiting list" },
        ],
      },
    });
  });

  it("題目卷沒有這一題就查不到", () => {
    expect(resultPromptsOf(formPaper).get("q99")).toBeUndefined();
  });
});
