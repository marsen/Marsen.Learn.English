import { selectedTake, type Slice } from "./slice";

/**
 * 聽錄音作答（#307）和錄音檢查發現的問題，標在對應的片段上（審題畫面點了跳到那一片）。
 * 聽錄音作答只知道是哪一輪（turn），不知道是哪一句：標在那一輪的第一片；對不到任何一片就標在整套。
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
  /** 對不到任何一片的（例如舊題組沒有片段、完整考卷） */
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
  // 聽錄音作答的輪編號可能是 s1-t12：完整考卷的片段輪也是 s1-t12（直接對），單一題組是 t12（拿掉前綴再對）
  const firstOfTurn = (turn: string | null) =>
    turn === null
      ? undefined
      : slices.find(
          (s) =>
            !s.gone &&
            s.turn !== null &&
            (s.turn === turn || s.turn === turn.replace(/^s\d+-/, "")),
        );
  const place = (turns: (string | null)[], issue: SliceIssue) => {
    const hits = [
      ...new Set(turns.map((x) => firstOfTurn(x)?.id).filter((x) => x !== undefined)),
    ];
    if (hits.length === 0) unplaced.push(issue);
    for (const id of hits) add(id, issue);
  };
  for (const w of listen?.wrong ?? [])
    place(w.turns, {
      kind: "listen",
      check: w.check,
      level: w.level,
      why: w.why,
      questionNumber: w.questionNumber,
    });
  for (const u of listen?.unclear ?? [])
    place([u.turn], {
      kind: "listen",
      check: null,
      level: null,
      why: u.what,
      questionNumber: null,
    });
  return { bySlice, unplaced };
}
