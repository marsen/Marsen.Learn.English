import { describe, it, expect } from "vitest";
import type {
  AttemptResultView,
  QuestionResultView,
} from "@/application/exam/examResult";
import {
  nextStepsFor,
  resultGroups,
  resultPath,
  showSectionJump,
  visibleItems,
  wrongCount,
} from "./resultView";
import { safeRedirectPath } from "@/domain/auth/safeRedirect";

function q(number: number, correct: boolean, section: number | null): QuestionResultView {
  return {
    questionId: `q${number}`,
    number,
    given: correct ? "a" : "",
    expected: null,
    accepted: [],
    correct,
    prompt: null,
    section,
    evidence: null,
  };
}

function view(
  results: QuestionResultView[],
  sections: AttemptResultView["sections"],
): AttemptResultView {
  return {
    attemptId: "a1",
    setId: "s1",
    title: "T",
    submittedAt: new Date("2026-12-01T00:00:00Z"),
    score: results.filter((r) => r.correct).length,
    total: results.length,
    answerKeyVisible: false,
    results,
    sections,
    band: null,
  };
}

describe("wrongCount", () => {
  it("應該算答錯（含空白）的題數", () => {
    expect(wrongCount([q(1, true, null), q(2, false, null), q(3, false, null)])).toBe(2);
  });
});

describe("resultGroups", () => {
  it("完整考卷應該一段一組，每組帶自己的錯題數", () => {
    const groups = resultGroups(
      view(
        [q(1, true, 1), q(2, false, 1), q(3, true, 2)],
        [
          { section: 1, correct: 1, total: 2 },
          { section: 2, correct: 1, total: 1 },
        ],
      ),
    );
    expect(groups.map((g) => [g.key, g.items.length, g.wrong])).toEqual([
      ["1", 2, 1],
      ["2", 1, 0],
    ]);
  });

  it("單段考卷應該整份一組、沒有段分數", () => {
    const groups = resultGroups(view([q(1, false, null), q(2, true, null)], []));
    expect(groups).toHaveLength(1);
    expect(groups[0].score).toBeNull();
    expect(groups[0].wrong).toBe(1);
  });

  it("對不到段的題目應該放在最後一組，不會消失", () => {
    const groups = resultGroups(
      view([q(1, true, 1), q(2, false, 9)], [{ section: 1, correct: 1, total: 1 }]),
    );
    expect(groups.map((g) => g.key)).toEqual(["1", "rest"]);
    expect(groups[1].wrong).toBe(1);
  });
});

describe("visibleItems", () => {
  const items = [q(1, true, null), q(2, false, null)];
  it("全部：照原樣", () => {
    expect(visibleItems(items, false).map((r) => r.number)).toEqual([1, 2]);
  });
  it("只看錯題：只留答錯的", () => {
    expect(visibleItems(items, true).map((r) => r.number)).toEqual([2]);
  });
});

describe("showSectionJump", () => {
  it("只有不只一段的完整考卷才顯示跳段", () => {
    expect(showSectionJump(view([], []))).toBe(false);
    expect(showSectionJump(view([], [{ section: 1, correct: 0, total: 0 }]))).toBe(false);
    expect(
      showSectionJump(
        view(
          [],
          [
            { section: 1, correct: 0, total: 0 },
            { section: 2, correct: 0, total: 0 },
          ],
        ),
      ),
    ).toBe(true);
  });
});

describe("nextStepsFor", () => {
  it("路人：註冊和回考卷清單，不給再考一次", () => {
    expect(nextStepsFor({ guest: true, canRetake: true })).toEqual([
      "signup",
      "examList",
    ]);
  });
  it("會員、還考得到：再考一次、考試紀錄、考卷清單", () => {
    expect(nextStepsFor({ guest: false, canRetake: true })).toEqual([
      "retake",
      "history",
      "examList",
    ]);
  });
  it("會員、考不到了（下架、刪除）：不放再考一次", () => {
    expect(nextStepsFor({ guest: false, canRetake: false })).toEqual([
      "history",
      "examList",
    ]);
  });
});

describe("resultPath", () => {
  it("應該是這份成績的站內路徑，且通過登入後回去的檢查", () => {
    const path = resultPath("3f1c-uuid");
    expect(path).toBe("/exam/result/3f1c-uuid");
    expect(safeRedirectPath(path)).toBe(path);
  });
  it("作答編號裡的特殊字元應該被編碼，不會變成別的路徑", () => {
    expect(resultPath("../x?y#z")).toBe("/exam/result/..%2Fx%3Fy%23z");
  });
});
