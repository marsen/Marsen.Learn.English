import { z } from "zod";
import type { Account } from "@/domain/account/account";
import { isStudioId } from "@/domain/studio/slice";
import {
  exportBlockOf,
  exportFolderName,
  type ExportBlock,
} from "@/domain/studio/export";
import type { QgWorkspace, SetExporter } from "./ports";
import { checkStudio } from "./studioGate";
import { bundleState, STUDIO_FORMAT } from "./studioView";

/** 一次最多匯出幾套（勾選的是 Sets 頁畫面上的題組，防止傳進一大串） */
export const EXPORT_MAX = 100;

export type ExportResult =
  | { ok: true; folder: string; count: number; opened: boolean }
  | { ok: false; reason: "denied" | "badRequest" | "notConfigured" }
  | { ok: false; reason: "exportFolderMissing"; location: string }
  /** 有幾套不能匯出：整批都不匯出（不會只匯出一半），列出哪幾套、為什麼 */
  | { ok: false; reason: "notReady"; sets: { id: string; block: ExportBlock }[] };

/** `studio` 的輸出只看打包狀態；格式不認得當作找不到 */
const stateSchema = z.object({
  format: z.literal(STUDIO_FORMAT),
  bundle: z.object({ state: bundleState }),
});

/**
 * 匯出到資料夾（#328）：勾選的題組都已打包、是最新的，才把各套的 set.json＋audio.mp3
 * 複製到 <目的資料夾>/qg-upload-<時間>/<編號>/，並在 Finder 打開。
 * 關卡同工作室（本機、管理員）；沒設定目的資料夾＝不能匯出。
 */
export class ExportStudioSets {
  constructor(
    private readonly workspace: QgWorkspace | null,
    private readonly exporter: SetExporter | null,
    private readonly now: () => Date,
  ) {}

  async execute(input: { actor: Account | null; ids: string[] }): Promise<ExportResult> {
    const gate = await checkStudio(this.workspace, input.actor);
    if (!gate.ok) return { ok: false, reason: "denied" };
    if (!this.exporter) return { ok: false, reason: "notConfigured" };
    const ids = [...new Set(input.ids)];
    if (ids.length === 0 || ids.length > EXPORT_MAX || !ids.every(isStudioId))
      return { ok: false, reason: "badRequest" };
    if (!(await this.exporter.isReady()))
      return {
        ok: false,
        reason: "exportFolderMissing",
        location: this.exporter.location,
      };

    const ws = gate.workspace;
    const checked = await Promise.all(
      ids.map(async (id) => {
        const raw = await ws.view(id);
        const parsed = raw === null ? null : stateSchema.safeParse(raw);
        const block = exportBlockOf(parsed?.success ? parsed.data.bundle.state : null);
        const files = block === null ? await ws.bundleFiles(id) : null;
        return { id, block: block ?? (files ? null : "missing"), files };
      }),
    );
    const blocked = checked.flatMap((c) =>
      c.block ? [{ id: c.id, block: c.block }] : [],
    );
    if (blocked.length > 0) return { ok: false, reason: "notReady", sets: blocked };

    const folder = await this.exporter.makeFolder(exportFolderName(this.now()));
    for (const c of checked) await this.exporter.copy(c.files ?? [], folder, c.id);
    const opened = await this.exporter.reveal(folder);
    return { ok: true, folder, count: ids.length, opened };
  }
}
