"use server";

import { revalidateLocalized } from "@/app/lib/revalidate";
import { z } from "zod";
import type { CommandResult } from "@/application/studio/studio";
import type { ExportResult } from "@/application/studio/exportSets";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { exportStudioSets, runStudioCommand } from "@/infrastructure/di/studioContainer";

const commandSchema = z.discriminatedUnion("kind", [
  z.object({ kind: z.literal("retake"), id: z.string(), slice: z.string() }),
  z.object({
    kind: z.literal("pick"),
    id: z.string(),
    slice: z.string(),
    take: z.number().int(),
  }),
  z.object({ kind: z.literal("bundle"), id: z.string() }),
  z.object({ kind: z.literal("listen"), id: z.string() }),
]);

/**
 * 工作室的指令（重錄、選版、打包、聽錄音作答）。兩道關卡在用例裡再檢查一次，不靠頁面擋（story 04 AC-5）。
 * 跑完更新這一套的畫面（新的錄音、版本、打包狀態），不用重新整理。
 */
export async function studioCommandAction(input: unknown): Promise<CommandResult> {
  const parsed = commandSchema.safeParse(input);
  if (!parsed.success) return { ok: false, reason: "badRequest" };
  const result = await runStudioCommand().execute({
    actor: await getCurrentAccount(),
    command: parsed.data,
  });
  if (result.ok || result.reason === "failed") {
    revalidateLocalized(`/admin/sets/${parsed.data.id}/edit`);
  }
  return result;
}

/** 匯出到資料夾（#328）：Sets 頁勾選的題組。關卡在用例裡檢查（本機、管理員），只複製檔案，不改資料庫 */
export async function exportSetsAction(input: unknown): Promise<ExportResult> {
  const parsed = z.array(z.string()).safeParse(input);
  if (!parsed.success) return { ok: false, reason: "badRequest" };
  return exportStudioSets().execute({
    actor: await getCurrentAccount(),
    ids: parsed.data,
  });
}
