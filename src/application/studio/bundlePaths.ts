import { z } from "zod";
import type { Account } from "@/domain/account/account";
import { isStudioId } from "@/domain/studio/slice";
import { bundleBlockOf, type BundleBlock } from "@/domain/studio/bundleReady";
import type { QgWorkspace } from "./ports";
import { checkStudio } from "./studioGate";
import { bundleState, STUDIO_FORMAT } from "./studioView";

/** 一次最多幾套（勾選的是 Sets 頁畫面上的題組，防止傳進一大串） */
export const BUNDLE_PATHS_MAX = 100;

export type BundlePathsResult =
  | { ok: true; paths: string[] }
  | { ok: false; reason: "denied" | "badRequest" }
  /** 有幾套不行：整批都不給（不會只給一半），列出哪幾套、為什麼 */
  | { ok: false; reason: "notReady"; sets: { id: string; block: BundleBlock }[] };

/** `studio` 的輸出只看打包狀態；格式不認得當作找不到 */
const stateSchema = z.object({
  format: z.literal(STUDIO_FORMAT),
  bundle: z.object({ state: bundleState }),
});

/**
 * 勾選題組的打包成品資料夾路徑（#328），瀏覽器端複製到剪貼簿。
 * 勾選的都已打包、是最新的才給；關卡同工作室（本機、管理員）。
 */
export class GetBundlePaths {
  constructor(private readonly workspace: QgWorkspace | null) {}

  async execute(input: {
    actor: Account | null;
    ids: string[];
  }): Promise<BundlePathsResult> {
    const gate = await checkStudio(this.workspace, input.actor);
    if (!gate.ok) return { ok: false, reason: "denied" };
    const ids = [...new Set(input.ids)];
    if (ids.length === 0 || ids.length > BUNDLE_PATHS_MAX || !ids.every(isStudioId))
      return { ok: false, reason: "badRequest" };

    const ws = gate.workspace;
    const checked = await Promise.all(
      ids.map(async (id) => {
        const raw = await ws.view(id);
        const parsed = raw === null ? null : stateSchema.safeParse(raw);
        const block = bundleBlockOf(parsed?.success ? parsed.data.bundle.state : null);
        const dir = block === null ? await ws.bundleDir(id) : null;
        return { id, block: block ?? (dir === null ? "missing" : null), dir };
      }),
    );
    const blocked = checked.flatMap((c) =>
      c.block ? [{ id: c.id, block: c.block }] : [],
    );
    if (blocked.length > 0) return { ok: false, reason: "notReady", sets: blocked };
    return { ok: true, paths: checked.flatMap((c) => (c.dir ? [c.dir] : [])) };
  }
}
