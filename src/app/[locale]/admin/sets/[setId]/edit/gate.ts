import { notFound, redirect } from "next/navigation";
import type { StudioGate } from "@/application/studio/studioGate";
import { localePath } from "@/infrastructure/i18n/localePath";

/**
 * 工作室關卡沒過時怎麼離開：環境關卡 → 404（看不出工作室存在）；沒登入 → 先去登入；
 * 沒權限 → 跟其他管理頁一樣顯示共用錯誤頁（#335）。資料夾找不到不在這裡處理（頁面顯示位置）。
 */
export async function leaveIfDenied(
  gate: { ok: true } | Exclude<StudioGate, { ok: true }> | { ok: false; reason: string },
  back: string,
): Promise<void> {
  if (gate.ok || gate.reason === "missingFolder") return;
  if (gate.reason === "notFound") notFound();
  if (gate.reason === "login")
    redirect(await localePath(`/login?redirect=${encodeURIComponent(back)}`));
  if (gate.reason === "forbidden") notFound();
}
