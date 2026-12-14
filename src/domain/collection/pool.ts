import type { ExamSet } from "@/domain/examSet/examSet";

type PoolSet = Pick<ExamSet, "status" | "access"> & Partial<Pick<ExamSet, "deletedAt">>;

/**
 * 可解鎖池（#370）：發放規則從這裡挑考卷，學生擁有的考卷也要在這裡面才考得到。
 * - 上架（members）才算；公開考卷誰都能考，不在池裡；下架、刪除的不算
 * - 不等老師審完（2026-12-15 定案 4）：待審的也算
 * - 老師退回的不算：確認有錯，不再讓人開新的一場（擁有不收回，修好覆蓋、再上架就回來）
 * 池子＝這個條件成立、而且這個帳號還沒有效擁有的考卷。
 */
export function isUnlockable(set: PoolSet): boolean {
  return set.access === "members" && !set.deletedAt && set.status !== "rejected";
}
