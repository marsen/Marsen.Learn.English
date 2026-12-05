import { notFound, redirect } from "next/navigation";
import type { StudioGate } from "@/application/studio/studioGate";

/**
 * 工作室關卡沒過時怎麼離開：環境關卡 → 404（看不出工作室存在）；沒登入 → 先去登入；
 * 沒權限 → 跟其他管理頁一樣回總覽說沒權限。資料夾找不到不在這裡處理（頁面顯示位置）。
 */
export function leaveIfDenied(
  gate: { ok: true } | Exclude<StudioGate, { ok: true }> | { ok: false; reason: string },
  back: string,
): void {
  if (gate.ok || gate.reason === "missingFolder") return;
  if (gate.reason === "notFound") notFound();
  if (gate.reason === "login") redirect(`/login?redirect=${encodeURIComponent(back)}`);
  if (gate.reason === "forbidden") redirect("/admin?denied=1");
}
