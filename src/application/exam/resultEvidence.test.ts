import { describe, it, expect } from "vitest";
import { evidenceByQuestion } from "./resultEvidence";

describe("evidenceByQuestion", () => {
  it("每題對到依據那一句的說話者、整句和引文", () => {
    const m = evidenceByQuestion({
      turns: [
        { id: "t1", speaker: "A", text: "Hello there." },
        { id: "t2", speaker: "B", text: "I live at 37 Maple Court." },
      ],
      evidence: [{ questionId: "q01", turn: "t2", quote: "37 Maple Court" }],
    });
    expect(m.get("q01")).toEqual({
      speaker: "B",
      text: "I live at 37 Maple Court.",
      quote: "37 Maple Court",
    });
    expect(m.size).toBe(1);
  });

  it("沒有逐字稿（2.1 以前的題組）或句子找不到，就沒有依據", () => {
    expect(evidenceByQuestion(null).size).toBe(0);
    const m = evidenceByQuestion({
      turns: [],
      evidence: [{ questionId: "q01", turn: "t9", quote: "x" }],
    });
    expect(m.get("q01")).toBeUndefined();
  });
});
