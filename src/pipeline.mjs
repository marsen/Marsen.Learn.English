// 流程中「文字生成」那幾步的共用邏輯：組 prompt、把回覆組回檔案並登記指紋。
// CLI 與文字提供者（providers/text）都透過這裡，不直接碰檔案格式。
import { readFileSync, writeFileSync } from "node:fs";
import { basename, join } from "node:path";
import { buildPlanPrompt, buildScriptPrompt, buildBlindPrompt } from "./core/prompt.mjs";
import { assemblePlan, assembleScript } from "./core/assemble.mjs";
import { hasMeta, loadMeta, saveMeta, stamp, readSet, retryAllowed, MAX_RETRIES } from "./core/meta.mjs";

const readJson = (p) => JSON.parse(readFileSync(p, "utf8"));

// prompt 的種類（給 AI 的）與組回檔案的種類（盲答的回覆存成 check）
export const PROMPT_KINDS = ["plan", "script", "blind"];
export const ASSEMBLE_KINDS = ["plan", "script", "check"];
export const assembleKindOf = (promptKind) => (promptKind === "blind" ? "check" : promptKind);

export class RetryLimitError extends Error {}

export function buildPrompt({ kind, dir, content }) {
  const { topics, profile } = content;
  const load = (n) => readJson(join(dir, n));
  const skeleton = load("skeleton.json");
  const topic = topics.find((t) => t.id === skeleton.topic);
  const builders = {
    plan: () => buildPlanPrompt({ topic, skeleton, profile }),
    script: () => buildScriptPrompt({ topic, plan: load("plan.json"), profile }),
    blind: () => buildBlindPrompt({ paper: load("paper.json"), script: load("script.json") }),
  };
  if (!builders[kind]) throw new Error(`不認得的 prompt 種類：${kind}（可用：${PROMPT_KINDS.join("、")}）`);
  return builders[kind]();
}

// 把 AI 的回覆（已解析的 JSON）組成題組檔案並登記。kind：plan | script | check。回傳寫入的檔案路徑。
export function applyResponse({ dir, kind, input, model = "unspecified", mode = "manual", force = false }) {
  const setId = basename(dir);
  const extra = { model, mode };
  const record = (stage, extraStage = extra) => {
    if (!hasMeta(dir)) return false;
    const meta = loadMeta(dir); const set = readSet(dir);
    stamp(meta, set, stage, extraStage); saveMeta(dir, meta, set);
    return true;
  };
  if (hasMeta(dir) && (kind === "plan" || kind === "script") && !retryAllowed(loadMeta(dir), kind) && !force) {
    throw new RetryLimitError(`已重寫 ${MAX_RETRIES} 次仍未通過驗證，請人工處理（或加 --force）`);
  }
  if (kind === "plan") {
    const file = join(dir, "plan.json");
    writeFileSync(file, JSON.stringify(assemblePlan({ skeleton: readJson(join(dir, "skeleton.json")), values: input, setId }), null, 2) + "\n");
    record("plan");
    return file;
  }
  if (kind === "script") {
    const file = join(dir, "script.json");
    writeFileSync(file, JSON.stringify(assembleScript({ script: input, setId }), null, 2) + "\n");
    record("script");
    return file;
  }
  if (kind === "check") {
    const file = join(dir, "check.json");
    writeFileSync(file, JSON.stringify({ set_id: setId, ...input }, null, 2) + "\n");
    record("blind", { ...extra, warnings: null });
    return file;
  }
  throw new Error(`不認得的種類：${kind}（可用：${ASSEMBLE_KINDS.join("、")}）`);
}

// 用「文字提供者」跑一步：組 prompt → 交給提供者 → 有回覆就組回檔案；還在等（人工模式）就回報要做什麼。
export async function runTextStep({ provider, kind, dir, content, model, force = false }) {
  const prompt = buildPrompt({ kind, dir, content });
  const out = await provider.generate({ kind, prompt, dir });
  if (out.status === "pending") return out;
  const file = applyResponse({ dir, kind: assembleKindOf(kind), input: out.data, model: out.model ?? model ?? provider.name, mode: provider.name, force });
  return { status: "done", file, provider: provider.name };
}
