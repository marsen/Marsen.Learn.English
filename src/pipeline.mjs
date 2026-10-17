// AI 步驟（plan、script、blind）的共用流程：組 prompt、把回覆組回檔案並登記指紋、用文字提供者跑一步。
// 各步驟自己的 prompt 與組裝規則在 steps/<名稱>/ 底下；這裡只做通用的部分。
import { readFileSync, writeFileSync } from "node:fs";
import { basename, join } from "node:path";
import { aiSteps } from "./steps/index.mjs";
import { RetryLimitError } from "./core/errors.mjs";
import { hasMeta, loadMeta, saveMeta, stamp, readSet, retryAllowed, MAX_RETRIES } from "./core/meta.mjs";

export { RetryLimitError };
const readJson = (p) => JSON.parse(readFileSync(p, "utf8"));

// prompt 的種類（給 AI 的）與組回檔案的種類（盲答的回覆存成 check）
export const PROMPT_KINDS = Object.keys(aiSteps);
export const ASSEMBLE_KINDS = ["plan", "script", "check"];
export const assembleKindOf = (promptKind) => (promptKind === "blind" ? "check" : promptKind);
const stepOfKind = (kind) => aiSteps[kind === "check" ? "blind" : kind];

export function buildPrompt({ kind, dir, content }) {
  const step = aiSteps[kind];
  if (!step) throw new Error(`不認得的 prompt 種類：${kind}（可用：${PROMPT_KINDS.join("、")}）`);
  const load = (n) => readJson(join(dir, n));
  const topic = content.topics.find((t) => t.id === load("skeleton.json").topic);
  return step.prompt({ load, topic, profile: content.profile });
}

// 把 AI 的回覆（已解析的 JSON）組成題組檔案並登記。kind：plan | script | check。回傳寫入的檔案路徑。
export function applyResponse({ dir, kind, input, model = "unspecified", mode = "manual", force = false }) {
  const step = stepOfKind(kind);
  if (!step) throw new Error(`不認得的種類：${kind}（可用：${ASSEMBLE_KINDS.join("、")}）`);
  if (step.retries && hasMeta(dir) && !retryAllowed(loadMeta(dir), step.name) && !force) {
    throw new RetryLimitError(`已重寫 ${MAX_RETRIES} 次仍未通過驗證，請人工處理（或加 --force）`);
  }
  const load = (n) => readJson(join(dir, n));
  const data = step.assemble({ load, input, setId: basename(dir) });
  const file = join(dir, step.produces);
  writeFileSync(file, JSON.stringify(data, null, 2) + "\n");
  if (hasMeta(dir)) {
    const meta = loadMeta(dir); const set = readSet(dir);
    stamp(meta, set, step.stage, { model, mode, ...(step.stageExtra ?? {}) });
    saveMeta(dir, meta, set);
  }
  return file;
}

// 用「文字提供者」跑一步：組 prompt → 交給提供者 → 有回覆就組回檔案；還在等（人工模式）就回報要做什麼。
export async function runTextStep({ provider, kind, dir, content, model, force = false }) {
  const prompt = buildPrompt({ kind, dir, content });
  const out = await provider.generate({ kind, prompt, dir });
  if (out.status === "pending") return out;
  const file = applyResponse({ dir, kind: assembleKindOf(kind), input: out.data, model: out.model ?? model ?? provider.name, mode: provider.name, force });
  return { status: "done", file, provider: provider.name };
}
