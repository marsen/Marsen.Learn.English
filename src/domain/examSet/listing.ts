import type { ExamAccess, ExamSet } from "./examSet";

/*
 * 下架後多久才能用同一個編號覆蓋上傳（#364）：由呼叫端傳入 waitMs（環境變數 SET_UNLIST_WAIT_SECONDS）。
 * 正式環境 60 分，不照錄音長度算。理由：下架後不能開始新考試，進行中的作答最晚「錄音長度＋10 分」結束（一份約 30–40 分）。
 * 本機可以設短一點，驗收不用等。
 */

/**
 * 上下架狀態（#364）：
 * - listed：上架（公開或會員）
 * - unlisting：下架中，下架未滿 waitMs，可能還有人在考，不能覆蓋
 * - unlisted：已下架，滿 waitMs（或沒記到下架時間），可以同編號覆蓋
 */
export type ListingState = "listed" | "unlisting" | "unlisted";

type Listing = Pick<ExamSet, "access" | "unlistedAt">;

/**
 * 下架時間是 null（新上傳的、#364 之前就下架的）當作已下架：
 * 新上傳的從沒開放過；舊資料有人還在考的，由覆蓋前檢查作答擋下（UploadExamSet）。
 */
export function listingStateOf(set: Listing, now: Date, waitMs: number): ListingState {
  if (set.access !== "unlisted") return "listed";
  if (set.unlistedAt && now.getTime() - set.unlistedAt.getTime() < waitMs)
    return "unlisting";
  return "unlisted";
}

/** 下架中還要幾分鐘才能覆蓋（無條件進位，至少 1）；不是下架中回 null */
export function minutesUntilOverwritable(
  set: Listing,
  now: Date,
  waitMs: number,
): number | null {
  if (listingStateOf(set, now, waitMs) !== "unlisting" || !set.unlistedAt) return null;
  const left = set.unlistedAt.getTime() + waitMs - now.getTime();
  return Math.max(1, Math.ceil(left / 60_000));
}

/** 下架中的倒數進度（#364，題組清單「下架中」按鈕的動畫用）：已經過多久、總共要等多久 */
export type UnlistingProgress = { elapsedMs: number; waitMs: number };

/** 不是下架中回 null（上架、已下架、沒記到下架時間的） */
export function unlistingProgressOf(
  set: Listing,
  now: Date,
  waitMs: number,
): UnlistingProgress | null {
  if (listingStateOf(set, now, waitMs) !== "unlisting" || !set.unlistedAt) return null;
  return { elapsedMs: now.getTime() - set.unlistedAt.getTime(), waitMs };
}

/**
 * 設開放對象後的下架時間：
 * - 改成上架、公開 → null
 * - 本來就下架 → 保留原本的（重送一次下架不重新計時）
 * - 從上架改成下架 → 現在
 */
export function unlistedAtAfter(
  current: Listing,
  next: ExamAccess,
  now: Date,
): Date | null {
  if (next !== "unlisted") return null;
  if (current.access === "unlisted") return current.unlistedAt;
  return now;
}

/** 不能同編號覆蓋的原因（代碼；文字在翻譯檔 errors.upload.*） */
export type OverwriteBlock = "setDeleted" | "setListed" | "setUnlisting";

/**
 * 能不能用同一個編號覆蓋這套題：已刪除的不行（#345 規則不變）、上架中不行、下架中不行；已下架可以（回 null）。
 * 這裡只看題組本身；還有沒有人在考由 UploadExamSet 另外看作答。
 */
export function overwriteBlockOf(
  set: Listing & Pick<ExamSet, "deletedAt">,
  now: Date,
  waitMs: number,
): OverwriteBlock | null {
  if (set.deletedAt) return "setDeleted";
  const state = listingStateOf(set, now, waitMs);
  if (state === "listed") return "setListed";
  if (state === "unlisting") return "setUnlisting";
  return null;
}
