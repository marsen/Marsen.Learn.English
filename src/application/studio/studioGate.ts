import type { Account } from "@/domain/account/account";
import { can } from "@/domain/account/permission";
import type { QgWorkspace } from "./ports";

/**
 * 工作室的兩道關卡（story 04），頁面、伺服器端動作、錄音都經過這裡：
 * 1. 環境關卡：不是正式環境、而且設定了出題資料夾 → workspace 才不是 null；沒過＝當作不存在（404），連管理員也一樣
 * 2. 權限關卡：要有「工作室」功能（只有管理員）；沒登入先去登入，沒權限跟其他管理頁一樣擋下
 * 兩道都過了，資料夾不在或不是出題資料夾 → 明講找不到（不顯示半套資料）。
 */
export type StudioGate =
  | { ok: true; workspace: QgWorkspace }
  | { ok: false; reason: "notFound" | "login" | "forbidden" }
  | { ok: false; reason: "missingFolder"; location: string };

export async function checkStudio(
  workspace: QgWorkspace | null,
  actor: Account | null,
): Promise<StudioGate> {
  if (!workspace) return { ok: false, reason: "notFound" };
  if (!actor) return { ok: false, reason: "login" };
  if (!can(actor.roles, "useStudio")) return { ok: false, reason: "forbidden" };
  if (!(await workspace.isReady()))
    return { ok: false, reason: "missingFolder", location: workspace.location };
  return { ok: true, workspace };
}
