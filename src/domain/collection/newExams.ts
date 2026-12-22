import type { GrantSource } from "./holding";

/** 發放規則送的一筆有效擁有（#370 新考卷通知）：哪一份、哪條規則送的、通知過了沒 */
export type GrantedHolding = {
  setId: string;
  source: GrantSource;
  /** 氣泡顯示過的時間；null＝還沒通知 */
  notifiedAt: Date | null;
};

export type NewExams = {
  /** 「新」標籤：規則送的、這個帳號還沒開考過（交卷、還沒交都算開考過） */
  fresh: Set<string>;
  /** 氣泡要報的：「新」而且還沒通知過（照擁有清單的順序） */
  announce: string[];
};

/**
 * 新考卷（#370 追加）：學生拿到註冊送、每週送的考卷時跳一次氣泡、卡片標「新」。
 * - 「新」不另存狀態：規則送的＋沒有作答紀錄，第一次開考就自然消失
 * - 氣泡看一次就消失：顯示時記 notifiedAt，之後不再報；已經開考過的也不報
 * - legacy、trial 不算新（舊會員補發的、自己考過的）
 */
export function newExamsOf(
  granted: readonly GrantedHolding[],
  startedSetIds: ReadonlySet<string>,
): NewExams {
  const unopened = granted.filter((g) => !startedSetIds.has(g.setId));
  return {
    fresh: new Set(unopened.map((g) => g.setId)),
    announce: unopened.filter((g) => g.notifiedAt === null).map((g) => g.setId),
  };
}
