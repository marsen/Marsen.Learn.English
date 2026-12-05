import { selectedTake, type Slice } from "./slice";

/**
 * 錄音檢查和聽錄音作答（#307）發現的問題。
 * 錄音檢查是一片一片做的：標在那一片。聽錄音作答只知道是哪一輪、說的常是題目或拼字，不一定是哪一句念錯：
 * 不標在片段上（Marsen 2026-12-06：標在第一片看不懂），列在整套；錄音換過（結果是舊的）就不列。
 */

/** 聽錄音作答的結果（出題工具的 listen/result.json），只取要用的欄位 */
export type ListenResult = {
  /** 錄音換過了，結果是舊的 */
  stale: boolean;
  wrong: {
    questionNumber: number | null;
    check: string | null;
    level: string | null;
    why: string;
    turns: string[];
  }[];
  unclear: { turn: string | null; what: string }[];
};

export type SliceIssue =
  | { kind: "check"; why: string | null; heard: string | null }
  | {
      kind: "listen";
      check: string | null;
      level: string | null;
      why: string;
      questionNumber: number | null;
    };

export type IssueMap = {
  /** 片段編號 → 問題 */
  bySlice: Map<string, SliceIssue[]>;
  /** 整套的問題（聽錄音作答） */
  unplaced: SliceIssue[];
};

export function issuesOf(
  slices: readonly Slice[],
  listen: ListenResult | null,
): IssueMap {
  const bySlice = new Map<string, SliceIssue[]>();
  const add = (id: string, i: SliceIssue) =>
    bySlice.set(id, [...(bySlice.get(id) ?? []), i]);
  for (const s of slices) {
    if (s.gone) continue;
    const t = selectedTake(s);
    if (t?.ok === false) add(s.id, { kind: "check", why: t.why, heard: t.heard });
  }
  const unplaced: SliceIssue[] = [];
  if (listen && !listen.stale) {
    for (const w of listen.wrong)
      unplaced.push({
        kind: "listen",
        check: w.check,
        level: w.level,
        why: w.why,
        questionNumber: w.questionNumber,
      });
    for (const u of listen.unclear)
      unplaced.push({
        kind: "listen",
        check: null,
        level: null,
        why: u.what,
        questionNumber: null,
      });
  }
  return { bySlice, unplaced };
}
