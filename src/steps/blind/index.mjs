// 步驟：blind（AI）— 盲答
// 讀：paper.json、script.json　寫：check.json
// 用一個全新的 AI 對話，只給題目卷與逐字稿，不給答案，讓它模擬考生作答。
// 之後由 blind-compare 與標準答案比對。給 AI 的 prompt 樣板在同資料夾的 prompt.md。
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { fill, readPrompt } from "../../core/prompt-kit.mjs";

const here = dirname(fileURLToPath(import.meta.url));

// 盲答只拿到題目卷與逐字稿的 turns，不給 evidence、不給答案。
export function buildBlindPrompt({ paper, script }) {
  const form = [
    `Title: ${paper.title}`, `Instruction: ${paper.instruction}`,
    ...paper.rows.map((r) => { const line = r.parts.map((p) => (p.blank ? `[${p.blank}] ______` : p.text)).join(" "); return `- ${r.inline ? line : `${r.label}: ${line}`}${r.section ? `   (section: ${r.section})` : ""}`; }),
  ].join("\n");
  const transcript = script.turns.map((t) => `${t.speaker}: ${t.text}`).join("\n");
  return fill(readPrompt(here), { FORM: form, TRANSCRIPT: transcript });
}

export default {
  name: "blind",
  kind: "ai",
  needs: ["paper.json", "script.json"],
  produces: "check.json",
  stage: "blind",
  stageExtra: { warnings: null },   // 還沒比對，警示數先留空
  retries: false,
  prompt: ({ load }) => buildBlindPrompt({ paper: load("paper.json"), script: load("script.json") }),
  assemble: ({ input, setId }) => ({ set_id: setId, ...input }),
};
