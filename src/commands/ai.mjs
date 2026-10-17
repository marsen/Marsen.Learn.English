// 指令：prompt、assemble、generate — AI 步驟的操作入口（人工模式的三個動作）
//   prompt    印出給 AI 的 prompt
//   assemble  把 AI 的回覆（JSON 檔）組回題組
//   generate  透過文字提供者跑一步（人工模式：先寫出 prompt 等人貼回覆，有回覆就組回去）
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { AssembleError, StepError } from "../core/errors.mjs";
import { ASSEMBLE_KINDS, PROMPT_KINDS, RetryLimitError, applyResponse, buildPrompt, runTextStep } from "../pipeline.mjs";
import { getTextProvider } from "../providers/text/index.mjs";

const guard = (fn) => async (...a) => {
  try { return await fn(...a); } catch (e) {
    if (e instanceof RetryLimitError) throw new StepError(e.message, 1);
    if (e instanceof AssembleError) throw new StepError(`組裝失敗：${e.message}`, 1);
    throw e;
  }
};

export const prompt = {
  name: "prompt", kind: "command",
  run({ args, flags, content }) {
    const [kind, d] = args;
    if (!PROMPT_KINDS.includes(kind) || !d) throw new StepError("用法：prompt plan|script|blind <set 資料夾> [--out 檔案]", 2);
    const text = buildPrompt({ kind, dir: resolve(d), content });
    if (flags.out) { writeFileSync(flags.out, text); return { stderr: [`已寫入 ${flags.out}`] }; }
    process.stdout.write(text);
    return {};
  },
};

export const assemble = {
  name: "assemble", kind: "command",
  run: guard(({ args, flags }) => {
    const [kind, d, file] = args;
    if (!ASSEMBLE_KINDS.includes(kind) || !d || !file) throw new StepError("用法：assemble plan|script|check <set 資料夾> <AI 回覆.json> [--model 名稱] [--force]", 2);
    const out = applyResponse({ dir: resolve(d), kind, input: JSON.parse(readFileSync(resolve(file), "utf8")), model: flags.model ?? "unspecified", mode: "manual", force: flags.force === true });
    return { stdout: `已寫入 ${out}` };
  }),
};

export const generate = {
  name: "generate", kind: "command",
  run: guard(async ({ args, flags, content }) => {
    const [kind, d] = args;
    if (!PROMPT_KINDS.includes(kind) || !d) throw new StepError("用法：generate plan|script|blind <set 資料夾> [--text manual] [--model 名稱] [--force]", 2);
    const provider = getTextProvider(flags.text ?? "manual");
    const out = await runTextStep({ provider, kind, dir: resolve(d), content, model: flags.model, force: flags.force === true });
    // 等人貼回覆時以結束碼 3 結束，方便腳本判斷「還沒做完」
    return out.status === "pending" ? { stdout: out.instructions, exitCode: 3 } : { stdout: `已寫入 ${out.file}（${out.provider}）` };
  }),
};
