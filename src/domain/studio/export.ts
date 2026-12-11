/**
 * 匯出到資料夾（#328）：本機 Sets 頁勾選幾套，把打包好的 set.json＋audio.mp3 複製到一個新資料夾，
 * 再到正式站的上傳頁選這個資料夾（一套一個子資料夾，上傳頁已支援一次選多套）。
 */

/** 打包成品的狀態（出題工具 `studio` 給的）：只有 fresh（已打包、是最新的）可以匯出 */
export type BundleState = "none" | "fresh" | "stale" | "exam_only";

/** 不能匯出的原因：打包狀態不是最新，或是出題資料夾找不到這一套、成品檔案不齊（missing） */
export type ExportBlock = Exclude<BundleState, "fresh"> | "missing";

export function exportBlockOf(state: BundleState | null): ExportBlock | null {
  if (state === null) return "missing";
  return state === "fresh" ? null : state;
}

const pad = (n: number) => String(n).padStart(2, "0");

/** 每次匯出一個新資料夾：qg-upload-年月日-時分秒（本機時間），排序就是先後 */
export function exportFolderName(at: Date): string {
  const day = `${at.getFullYear()}${pad(at.getMonth() + 1)}${pad(at.getDate())}`;
  const time = `${pad(at.getHours())}${pad(at.getMinutes())}${pad(at.getSeconds())}`;
  return `qg-upload-${day}-${time}`;
}
