import type {
  AttemptResultView,
  QuestionResultView,
} from "@/application/exam/examResult";

/** 成績頁的一組題目：完整考卷一段一組；單段考卷整份一組；對不到段的放最後一組 */
export type ResultGroup = {
  key: string;
  /** 完整考卷的段分數；單段考卷、對不到段的那組是 null（不畫標題） */
  score: AttemptResultView["sections"][number] | null;
  items: QuestionResultView[];
  /** 這組錯幾題（空白也算錯） */
  wrong: number;
};

/** 錯幾題（空白也算錯） */
export function wrongCount(items: readonly QuestionResultView[]): number {
  return items.filter((r) => !r.correct).length;
}

/** 照 Section 分組；對不到段的題目（題目卷格式不認得）放最後，不讓它消失 */
export function resultGroups(result: AttemptResultView): ResultGroup[] {
  const groups: Omit<ResultGroup, "wrong">[] =
    result.sections.length > 0
      ? result.sections.map((s) => ({
          key: String(s.section),
          score: s,
          items: result.results.filter((r) => r.section === s.section),
        }))
      : [{ key: "all", score: null, items: result.results }];
  const grouped = new Set(groups.flatMap((g) => g.items));
  const rest = result.results.filter((r) => !grouped.has(r));
  if (rest.length > 0) groups.push({ key: "rest", score: null, items: rest });
  return groups.map((g) => ({ ...g, wrong: wrongCount(g.items) }));
}

/** 「只看錯題」時只留答錯的；「全部」照原樣 */
export function visibleItems(
  items: readonly QuestionResultView[],
  wrongOnly: boolean,
): QuestionResultView[] {
  return wrongOnly ? items.filter((r) => !r.correct) : [...items];
}

/** 跳段的錨點 */
export const sectionAnchor = (n: number) => `section-${n}`;

/** 跳段那條：只有完整考卷（不只一段）才顯示 */
export const showSectionJump = (result: AttemptResultView) => result.sections.length > 1;

/** 看完的下一步 */
export type NextStep = "signup" | "retake" | "history" | "examList";

/**
 * 頁尾的出口（#353）：
 * - 路人（看不到正解）：註冊、回考卷清單；不給再考一次
 * - 會員：再考一次（伺服器確認還考得到才有）、考試紀錄、考卷清單
 */
export function nextStepsFor(input: { guest: boolean; canRetake: boolean }): NextStep[] {
  if (input.guest) return ["signup", "examList"];
  return [...(input.canRetake ? (["retake"] as const) : []), "history", "examList"];
}

/** 註冊後回到正在看的這份成績（伺服器端仍會用 safeRedirectPath 再驗一次） */
export const resultPath = (attemptId: string) =>
  `/exam/result/${encodeURIComponent(attemptId)}`;
