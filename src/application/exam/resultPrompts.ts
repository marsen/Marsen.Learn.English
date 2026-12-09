import type { JsonObject } from "@/domain/examSet/examSet";
import { toSheetPapers, type PaperView } from "./paperView";
import type { ResultPrompt } from "./examResult";

/** 一題在題目卷上的樣子，加上它在第幾段（完整考卷；2.x 是 null） */
export type PromptEntry = { prompt: ResultPrompt; section: number | null };

/** 填空：每個空格對到它那一列；那一列沒有文字才補欄位名稱 */
function formPrompts(
  view: PaperView,
  section: number | null,
  out: Map<string, PromptEntry>,
) {
  for (const sec of view.sections)
    for (const row of sec.rows) {
      const hasText = row.parts.some((p) => p.kind === "text" && p.text.trim() !== "");
      for (const part of row.parts)
        if (part.kind === "blank")
          out.set(part.questionId, {
            section,
            prompt: {
              kind: "form",
              heading: sec.title,
              label: hasText ? null : row.label,
              parts: row.parts,
            },
          });
    }
}

/**
 * 結果卡上每一題的題目（照題目代號）。題目卷是考生本來就看得到的內容，不含答案。
 * 2.x 是填空；完整考卷逐段、逐區塊：填空、單選（題幹＋選項）、配對（項目＋整組選項）。
 */
export function resultPromptsOf(paper: JsonObject): Map<string, PromptEntry> {
  const out = new Map<string, PromptEntry>();
  const { paper: view, fullPaper } = toSheetPapers(paper);
  if (!fullPaper) {
    formPrompts(view, null, out);
    return out;
  }
  for (const sec of fullPaper.sections)
    for (const b of sec.blocks) {
      if (b.kind === "form") formPrompts(b.paper, sec.ielts, out);
      if (b.kind === "choice")
        for (const q of b.questions)
          out.set(q.questionId, {
            section: sec.ielts,
            prompt: { kind: "choice", stem: q.stem, options: q.options },
          });
      if (b.kind === "matching")
        for (const it of b.items)
          out.set(it.questionId, {
            section: sec.ielts,
            prompt: { kind: "matching", text: it.text, options: b.options },
          });
    }
  return out;
}
