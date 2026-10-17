// 文字提供者「人工模式」：把 prompt 存成檔案，由人（或 Claude Code）交給 AI，
// 再把 AI 的回覆存成 <set>/responses/<kind>.json；下次執行就會讀到並組回題組。
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

export function createManualProvider() {
  return {
    name: "manual",
    async generate({ kind, prompt, dir }) {
      const responseFile = join(dir, "responses", `${kind}.json`);
      if (existsSync(responseFile)) return { status: "done", data: JSON.parse(readFileSync(responseFile, "utf8")) };
      const promptFile = join(dir, "prompts", `${kind}.md`);
      mkdirSync(join(dir, "prompts"), { recursive: true });
      writeFileSync(promptFile, prompt);
      return {
        status: "pending", promptFile, responseFile,
        instructions: `已寫入 ${promptFile}。把它交給 AI（建議全新的對話），把回覆的 JSON 存成 ${responseFile}，再執行一次同樣的指令。`,
      };
    },
  };
}
