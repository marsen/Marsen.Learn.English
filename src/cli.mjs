#!/usr/bin/env node
// 入口：只做「指令名稱 → 步驟或指令」的分派，不放任何步驟的邏輯。
// 步驟在 src/steps/（順序見 steps/index.mjs）；維護與 AI 操作指令在 src/commands/。
import { fileURLToPath } from "node:url";
import { loadContent } from "./content.mjs";
import { runStep } from "./runner.mjs";
import { stepByName } from "./steps/index.mjs";
import { prompt, assemble, generate } from "./commands/ai.mjs";
import { preview, status, accept, stampCmd } from "./commands/tools.mjs";

// 指令名稱 → 步驟（注意：指令 blind 是「盲答比對」；叫 AI 做盲答用 generate blind／prompt blind）
const commands = {
  draw: stepByName("draw"),
  paper: stepByName("paper"),
  validate: stepByName("validate"),
  blind: stepByName("blind-compare"),
  review: stepByName("review"),
  speak: stepByName("speak"),
  bundle: stepByName("bundle"),
  prompt, assemble, generate, preview, status, accept, stamp: stampCmd,
};

const USAGE = `用法：
  node src/cli.mjs draw --seed 42 [--topic library-card] [--variant student] [--out sets/<id>]
  node src/cli.mjs paper <set 資料夾>
  node src/cli.mjs preview <set 資料夾>   產生 preview.html
  node src/cli.mjs prompt plan|script|blind <set 資料夾>   印出給 AI 的 prompt
  node src/cli.mjs assemble plan|script|check <set 資料夾> <AI 回覆.json>
  node src/cli.mjs generate plan|script|blind <set 資料夾> [--text manual]   透過文字提供者跑一步
  node src/cli.mjs speak <set 資料夾> [--speech kokoro] [--pause 20]   產生 audio/full.mp3 與 timing.json
  node src/cli.mjs bundle <set 資料夾> --out <資料夾> [--allow-unreviewed]   輸出 set.json + audio.mp3
  node src/cli.mjs blind <set 資料夾>   盲答與標準答案比對
  node src/cli.mjs validate <set 資料夾>
  node src/cli.mjs status <set 資料夾>   看整條指紋鏈哪裡過期
  node src/cli.mjs accept <set 資料夾> skeleton|plan|script --note "改了什麼"   手動改檔後重新認可
  node src/cli.mjs review <set 資料夾> --by 姓名   人工審核
  node src/cli.mjs stamp <set 資料夾> [--model 名稱]   給舊題組補 meta.json`;

// 把參數分成位置參數與旗標：--名稱 值　或單獨的 --名稱（布林）
export function parseArgs(argv) {
  const args = []; const flags = {};
  for (let i = 0; i < argv.length; i++) {
    const t = argv[i];
    if (!t.startsWith("--")) { args.push(t); continue; }
    const next = argv[i + 1];
    if (next !== undefined && !next.startsWith("--")) { flags[t.slice(2)] = next; i++; } else flags[t.slice(2)] = true;
  }
  return { args, flags };
}

export { loadContent };

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const [command, ...rest] = process.argv.slice(2);
  const step = commands[command];
  if (!step) { console.log(USAGE); process.exit(0); }
  const { args, flags } = parseArgs(rest);
  process.exitCode = await runStep(step, { args, flags, content: loadContent() });
}
