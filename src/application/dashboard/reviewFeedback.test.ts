import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { buildReviewView } from "@/application/examSet/reviewView";
import { toPublicTiming } from "@/domain/examSet/bundle";
import type { ExamSet, Transcript } from "@/domain/examSet/examSet";
import type { TeacherReview } from "@/domain/examSet/review";
import { reviewFeedback } from "./reviewFeedback";

const b = JSON.parse(
  readFileSync(
    new URL("../../../tests/fixtures/set.sample.json", import.meta.url),
    "utf8",
  ),
);
const set: ExamSet = {
  setId: b.set_id,
  title: b.title,
  topic: b.topic,
  questionCount: b.question_count,
  paper: b.paper,
  timing: toPublicTiming(b.timing),
  audioKey: "k",
  aiVerdict: "needs_human",
  schemaMinor: 0,
  status: "rejected",
  access: "unlisted",
  uploadedBy: "u",
  uploadedAt: new Date(),
  deletedAt: null,
  unlistedAt: null,
};
const turnIds: string[] = b.timing.events
  .filter((e: { type: string }) => e.type === "turn")
  .map((e: { id: string }) => e.id);
const transcript: Transcript = {
  turns: turnIds.map((id) => ({ id, speaker: "A", text: `line ${id}` })),
  evidence: b.answers.answers.map((a: { question_id: string }, i: number) => ({
    questionId: a.question_id,
    turn: turnIds[i],
    quote: `line ${turnIds[i]}`,
  })),
};
const review: TeacherReview = {
  setId: b.set_id,
  reviewerId: "t",
  decision: "rejected",
  verdicts: [
    { target: null, ok: true },
    { target: "q07", ok: false },
  ],
  comment: "Fix q07",
  notes: [
    { target: null, text: "[01:23] too fast" },
    { target: "q07", text: "accept early morning" },
  ],
  aiActions: [
    { ref: "finding:0", action: "edited", text: "Rewrite the line instead" },
    { ref: "finding:1", action: "deleted", text: "fine as is" },
  ],
  reviewedAt: new Date("2026-10-23T08:00:00Z"),
};
const secret = { setId: b.set_id, answers: b.answers, provenance: b.provenance };

describe("reviewFeedback", () => {
  it("應該帶上判定、整體意見、整套與每題的意見、AI 意見與老師的處理、逐字稿", () => {
    const text = reviewFeedback(
      buildReviewView(set, { ...secret, transcript }, review),
      "wang@marsen.me",
    );
    expect(text).toContain(`# Teacher review: ${b.set_id}`);
    expect(text).toContain("Decision: REJECTED");
    expect(text).toContain("Reviewer: wang@marsen.me · 2026-10-23");
    expect(text).toContain("Overall comment: Fix q07");
    const whole = text.slice(
      text.indexOf("## Whole set / audio"),
      text.indexOf("## Questions"),
    );
    expect(whole).toContain("- [Teacher] [01:23] too fast");
    expect(text).toContain("- [Teacher] accept early morning");
    expect(text).toContain("teacher rewrote] Teacher: Rewrite the line instead");
    expect(text).toContain("teacher says NOT a problem: fine as is]");
    expect(text).toContain("teacher agrees]");
    expect(text).toMatch(/### q01 · Q1 · Address · teacher: not checked\nAnswer: 37/);
    expect(text).toContain("q07 · Q7");
    expect(text).toMatch(/### q07 · Q7 [^\n]*· teacher: NEEDS FIXING/);
    expect(text).toContain("## Whole set / audio · teacher: OK");
    expect(text).toContain("## Transcript");
    expect(text).toContain("t1 ");
  });

  it("應該在沒有逐字稿的舊題組省略逐字稿，沒有意見的題目寫 no comments", () => {
    const text = reviewFeedback(
      buildReviewView(set, { ...secret, transcript: null }, null),
      null,
    );
    expect(text).toContain("Decision: NOT REVIEWED");
    expect(text).not.toContain("## Transcript");
    expect(text).toContain("- no comments");
  });
});

describe("reviewFeedback：完整考卷", () => {
  it("單選、配對附上 Section、選項與依據", async () => {
    const { parseFullExam } = await import("@/application/examSet/fullExamJson");
    const raw = JSON.parse(
      readFileSync(
        new URL("../../../tests/fixtures/exam.sample.json", import.meta.url),
        "utf8",
      ),
    );
    const r = parseFullExam(raw);
    if (!r.ok) throw new Error("fixture 不合格");
    const x = r.bundle;
    const full: ExamSet = {
      ...set,
      setId: x.set_id,
      paper: x.paper,
      timing: toPublicTiming(x.timing),
      questionCount: 40,
    };
    const text = reviewFeedback(
      buildReviewView(
        full,
        {
          setId: x.set_id,
          answers: x.answers,
          provenance: x.provenance,
          transcript: null,
        },
        null,
      ),
      null,
    );
    expect(text).toContain("### q11 · Q11 · Section 2 · Before their first shift");
    expect(text).toContain("Options: A. complete an online safety course. | B. ");
    expect(text).toContain("policy letter");
    expect(text).toMatch(
      /### q16 · Q16 · Section 2 · Garden team[^\n]*\nOptions: A\. needs a particular qualification/,
    );
    expect(text).toContain("### q31 · Q31 · Section 4");
  });
});

describe("reviewFeedback：整段意見", () => {
  const load = async () => {
    const { parseFullExam } = await import("@/application/examSet/fullExamJson");
    const raw = JSON.parse(
      readFileSync(
        new URL("../../../tests/fixtures/exam.sample.json", import.meta.url),
        "utf8",
      ),
    );
    const r = parseFullExam(raw);
    if (!r.ok) throw new Error("fixture 不合格");
    const x = r.bundle;
    const full: ExamSet = { ...set, setId: x.set_id, paper: x.paper };
    const view = (rv: TeacherReview | null) =>
      buildReviewView(
        full,
        {
          setId: x.set_id,
          answers: x.answers,
          provenance: x.provenance,
          transcript: null,
        },
        rv,
      );
    return view;
  };
  const part = (text: string, heading: string) => {
    const rest = text.slice(text.indexOf(heading) + heading.length);
    return rest.slice(0, rest.search(/\n## /));
  };
  const times = (text: string, s: string) => text.split(s).length - 1;

  it("整段意見、整段 AI 意見的原因和改寫都在正確的 Section，只出現一次，不混在整套", async () => {
    const view = await load();
    const whole = view(null).aiNotes.filter((n) => n.questionId === null);
    const [two, four] = [2, 4].map((s) => whole.find((n) => n.ieltsSection === s)!);
    const text = reviewFeedback(
      view({
        ...review,
        notes: [
          { target: null, text: "整套的話" },
          { target: "s2", text: "[05:00] 第二段的話" },
          { target: "q11", text: "第十一題的話" },
        ],
        aiActions: [
          { ref: two.ref, action: "deleted", text: "太嚴了" },
          { ref: four.ref, action: "edited", text: "老師改寫的話" },
        ],
      }),
      null,
    );
    const s2 = part(text, "## Section 2 (whole section)");
    expect(s2).toContain("- [Teacher] [05:00] 第二段的話");
    expect(s2).toContain("teacher says NOT a problem: 太嚴了]");
    expect(s2).toContain(two.message);
    const s4 = part(text, "## Section 4 (whole section)");
    expect(s4).toContain(`Teacher: 老師改寫的話\n  AI original: ${four.message}`);
    expect(part(text, "## Whole set / audio · teacher: OK")).toBe(
      "\n- [Teacher] 整套的話\n",
    );
    for (const once of ["第二段的話", "太嚴了", "老師改寫的話", "第十一題的話"])
      expect(times(text, once)).toBe(1);
    for (const n of whole) expect(times(text, n.message)).toBe(1);
    expect(text.match(/^## .*$/gm)).toEqual([
      "## Whole set / audio · teacher: OK",
      "## Section 1 (whole section)",
      "## Section 2 (whole section)",
      "## Section 3 (whole section)",
      "## Section 4 (whole section)",
      "## Questions",
    ]);
  });

  it("沒有意見的段寫 (none)；段號對不到的 AI 意見留在整套", async () => {
    const view = (await load())(null);
    const note = view.aiNotes.find((n) => n.questionId === null)!;
    const text = reviewFeedback(
      { ...view, aiNotes: [{ ...note, ieltsSection: 9, message: "對不到的段" }] },
      null,
    );
    expect(part(text, "## Whole set / audio · teacher: not checked")).toContain(
      "對不到的段",
    );
    expect(times(text, "對不到的段")).toBe(1);
    for (const n of [1, 2, 3, 4])
      expect(part(text, `## Section ${n} (whole section)`)).toBe("\n- (none)\n");
  });

  it("單段考卷沒有 Section 段落，整套到題目之間和原本一樣", () => {
    const text = reviewFeedback(
      buildReviewView(set, { ...secret, transcript: null }, review),
      null,
    );
    expect(text).not.toContain("whole section");
    expect(text).toMatch(
      /## Whole set \/ audio · teacher: OK\n(- .*\n(  .*\n)?)*- \[Teacher\] \[01:23\] too fast\n\n## Questions\n### q01/,
    );
  });
});
