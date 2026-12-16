import type { AiNote, ReviewView } from "@/application/examSet/reviewView";
import { sectionOfTarget, sectionsOf, type ReviewNote } from "@/domain/examSet/review";

/** [mm:ss] */
const clock = (seconds: number) => {
  const s = Math.max(0, Math.floor(seconds));
  return `[${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}]`;
};

/**
 * 老師審稿的回饋，整理成給 AI 看的文字（管理員複製後貼給 AI 修題，或存成
 * Question.Generator 的 prompts/script.feedback.md）。給 AI 讀，所以標題用英文。
 *
 * 內容：判定、整體意見；整套／錄音的意見；完整考卷每一段的整段意見；每一題的題目、答案、陷阱、出處，
 * 以及 AI 的意見（老師同意、改寫、或認為不是問題）和老師的意見；最後附逐字稿。
 */
export function reviewFeedback(view: ReviewView, reviewerEmail: string | null): string {
  const review = view.review;
  const actions = new Map((review?.aiActions ?? []).map((a) => [a.ref, a]));
  const notes = review?.notes ?? [];
  const verdictOf = (target: string | null) => {
    const v = review?.verdicts.find((x) => x.target === target);
    return v ? (v.ok ? "OK" : "NEEDS FIXING") : "not checked";
  };

  const aiLine = (n: AiNote) => {
    const source =
      n.kind === "warning"
        ? `Checker warning ${[n.warningId, n.rule].filter(Boolean).join(" ")}${n.aiRuling ? ` · AI ruling: ${n.aiRuling}` : ""}`
        : `AI review · ${[n.category, n.severity].filter(Boolean).join(" · ")}`;
    const suggestion = n.suggestion ? ` Suggestion: ${n.suggestion}` : "";
    const a = actions.get(n.ref);
    if (!a) return `- [${source} · teacher agrees] ${n.message}${suggestion}`;
    if (a.action === "edited")
      return `- [${source} · teacher rewrote] Teacher: ${a.text}\n  AI original: ${n.message}${suggestion}`;
    return `- [${source} · teacher says NOT a problem${a.text ? `: ${a.text}` : ""}] ${n.message}${suggestion}`;
  };
  const commentsFor = (
    ofAi: (n: AiNote) => boolean,
    ofTeacher: (n: ReviewNote) => boolean,
  ) => [
    ...view.aiNotes.filter(ofAi).map(aiLine),
    ...notes.filter(ofTeacher).map((n) => `- [Teacher] ${n.text}`),
  ];
  const questionIds = view.questions.map((q) => q.questionId);
  const sections = sectionsOf(view.questions);
  // 整段的 AI 意見屬於第幾段；段號對不到這份考卷的，留在整套
  const aiSection = (n: AiNote) =>
    n.questionId === null && n.ieltsSection !== null && sections.includes(n.ieltsSection)
      ? n.ieltsSection
      : null;
  const orNone = (lines: string[], none: string) => (lines.length > 0 ? lines : [none]);

  const decision = review
    ? review.decision === "approved"
      ? "APPROVED"
      : "REJECTED"
    : "NOT REVIEWED";
  const lines = [
    `# Teacher review: ${view.set.setId} (${view.set.title})`,
    `Decision: ${decision}`,
  ];
  if (review)
    lines.push(
      `Reviewer: ${reviewerEmail ?? "teacher"} · ${review.reviewedAt.toISOString().slice(0, 10)}`,
    );
  if (review?.comment) lines.push(`Overall comment: ${review.comment}`);

  lines.push(
    "",
    `## Whole set / audio · teacher: ${verdictOf(null)}`,
    ...orNone(
      commentsFor(
        (n) => n.questionId === null && aiSection(n) === null,
        (n) => n.target === null,
      ),
      "- (none)",
    ),
  );

  for (const section of sections)
    lines.push(
      "",
      `## Section ${section} (whole section)`,
      ...orNone(
        commentsFor(
          (n) => aiSection(n) === section,
          (n) => sectionOfTarget(n.target, questionIds) === section,
        ),
        "- (none)",
      ),
    );

  lines.push("", "## Questions");
  for (const q of view.questions) {
    lines.push(
      `### ${q.questionId} · Q${q.number}${q.ieltsSection !== null ? ` · Section ${q.ieltsSection}` : ""}${q.label ? ` · ${q.label}` : ""} · teacher: ${verdictOf(q.questionId)}`,
    );
    // 單選、配對：附上選項，AI 才知道答案字母指的是什麼
    if (q.options)
      lines.push(`Options: ${q.options.map((o) => `${o.key}. ${o.text}`).join(" | ")}`);
    const facts = [
      `Answer: ${q.answer}${q.accepted.length > 0 ? ` (also accepted: ${q.accepted.join(", ")})` : ""}`,
      q.answerType && `type ${q.answerType}`,
      q.answerPolicy && `policy ${q.answerPolicy}`,
      q.trap && `trap ${q.trap}${q.wrongValue ? ` (wrong value: ${q.wrongValue})` : ""}`,
      q.evidence &&
        `evidence ${q.evidence.turn}${q.evidence.start !== null ? ` ${clock(q.evidence.start)}` : ""}`,
    ];
    if (q.note) facts.push(`note: ${q.note}`);
    lines.push(facts.filter(Boolean).join(" · "));
    lines.push(
      ...orNone(
        commentsFor(
          (n) => n.questionId === q.questionId,
          (n) => n.target === q.questionId,
        ),
        "- no comments",
      ),
    );
  }

  if (view.turns) {
    lines.push("", "## Transcript (turn · start · speaker)");
    for (const t of view.turns)
      lines.push(
        `${t.id}${t.start !== null ? ` ${clock(t.start)}` : ""} ${t.speaker}: ${t.text}`,
      );
  }
  return lines.join("\n");
}
