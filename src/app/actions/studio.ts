"use server";

import { revalidateLocalized } from "@/app/lib/revalidate";
import { z } from "zod";
import { ROLES } from "@/domain/studio/roleVoice";
import type { CommandResult } from "@/application/studio/studio";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { runStudioCommand } from "@/infrastructure/di/studioContainer";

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
  ...(["audition", "revoice"] as const).map((kind) =>
    z.object({
      kind: z.literal(kind),
      id: z.string(),
      section: z.number().int().nullable(),
      role: z.enum(ROLES),
      voice: z.string(),
    }),
  ),
]);

/**
 * 工作室的指令（重錄、選版、打包、聽錄音作答、試聽聲音、整個角色換聲音）。兩道關卡在用例裡再檢查一次，不靠頁面擋（story 04 AC-5）。
 * 跑完更新這一套的畫面（新的錄音、版本、打包狀態），不用重新整理；打包題組時一起重組的完整考卷也更新。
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
  // 打包題組時一起重組的完整考卷（#372）：考卷頁也換新
  if (result.ok)
    for (const exam of result.exams) revalidateLocalized(`/admin/sets/${exam}/edit`);
  return result;
}
