/**
 * 複製打包成品的路徑（#328）：本機 Sets 頁勾選幾套，複製各套打包成品資料夾的路徑，
 * 到正式站上傳時在選擇視窗貼上。只有已打包、是最新的才給。
 */

/** 打包成品的狀態（出題工具 `studio` 給的） */
export type BundleState = "none" | "fresh" | "stale" | "exam_only";

/** 不給複製的原因：打包狀態不是最新，或是出題資料夾找不到這一套、成品檔案不齊（missing） */
export type BundleBlock = Exclude<BundleState, "fresh"> | "missing";

export function bundleBlockOf(state: BundleState | null): BundleBlock | null {
  if (state === null) return "missing";
  return state === "fresh" ? null : state;
}
