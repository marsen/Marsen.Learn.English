import { describe, it, expect } from "vitest";
import type { PublicTiming, TimingEvent, Transcript } from "@/domain/examSet/examSet";
import { evidenceByQuestion } from "./resultEvidence";

const transcript: Transcript = {
  turns: [
    { id: "t1", speaker: "A", text: "Hello there." },
    { id: "t2", speaker: "B", text: "I live at 37 Maple Court." },
    { id: "t3", speaker: "A", text: "Thank you." },
  ],
  evidence: [{ questionId: "q01", turn: "t2", quote: "37 Maple Court" }],
};

const timing = (events: unknown[], totalSeconds = 60): PublicTiming => ({
  totalSeconds,
  events: events as TimingEvent[],
});

/** t2 的時間換成指定的值，拿第 1 題的依據 */
const evidenceWith = (start: unknown, end: unknown) =>
  evidenceByQuestion(transcript, timing([{ type: "turn", id: "t2", start, end }])).get(
    "q01",
  );

describe("evidenceByQuestion", () => {
  it("每題對到依據那一句的說話者、整句、引文，和那句在錄音的起訖", () => {
    const m = evidenceByQuestion(
      transcript,
      timing([
        { type: "narration", id: "t2", start: 0, end: 5 },
        { type: "turn", id: "t1", start: 5, end: 7.5 },
        { type: "turn", id: "t2", start: 8.1, end: 12.34 },
        { type: "turn", id: "t3", start: 13, end: 14 },
      ]),
    );
    // 停在自己的 end（12.34），不是下一句的開始（13）
    expect(m.get("q01")).toEqual({
      speaker: "B",
      text: "I live at 37 Maple Court.",
      quote: "37 Maple Court",
      clip: { start: 8.1, end: 12.34 },
    });
    expect(m.size).toBe(1);
  });

  it("完整考卷的句子編號（s1-t2）照樣對得到", () => {
    const m = evidenceByQuestion(
      {
        turns: [
          { id: "s1-t2", speaker: "B", text: "One." },
          { id: "s2-t2", speaker: "C", text: "Two." },
        ],
        evidence: [
          { questionId: "q01", turn: "s1-t2", quote: "One" },
          { questionId: "q11", turn: "s2-t2", quote: "Two" },
        ],
      },
      timing([
        { type: "turn", id: "s1-t2", start: 1, end: 2 },
        { type: "turn", id: "s2-t2", start: 31, end: 32 },
      ]),
    );
    expect(m.get("q01")?.clip).toEqual({ start: 1, end: 2 });
    expect(m.get("q11")?.clip).toEqual({ start: 31, end: 32 });
  });

  it("沒有逐字稿（2.1 以前的題組）或句子找不到，就沒有依據", () => {
    expect(evidenceByQuestion(null, timing([])).size).toBe(0);
    const m = evidenceByQuestion(
      { turns: [], evidence: [{ questionId: "q01", turn: "t9", quote: "x" }] },
      timing([{ type: "turn", id: "t9", start: 1, end: 2 }]),
    );
    expect(m.get("q01")).toBeUndefined();
  });

  it("時間軸沒有這一句：只有起訖是 null，文字照給", () => {
    const m = evidenceByQuestion(
      transcript,
      timing([{ type: "turn", id: "t1", start: 0, end: 1 }]),
    );
    expect(m.get("q01")).toMatchObject({ text: "I live at 37 Maple Court.", clip: null });
  });

  it.each([
    ["沒有開始", undefined, 5],
    ["沒有結束", 1, undefined],
    ["不是數字", "1", "5"],
    ["null", null, 5],
    ["NaN", NaN, 5],
    ["無限大", 1, Infinity],
    ["負的開始", -0.1, 5],
    ["結束等於開始", 5, 5],
    ["結束早於開始", 5, 4],
    ["超過錄音總長", 58, 60.1],
  ])("時間不合理（%s）：起訖是 null，文字照給", (_name, start, end) => {
    expect(evidenceWith(start, end)).toMatchObject({
      quote: "37 Maple Court",
      clip: null,
    });
  });

  it("從 0 秒開始、剛好到錄音結束都算合理", () => {
    expect(evidenceWith(0, 60)?.clip).toEqual({ start: 0, end: 60 });
  });
});
