// 語音提供者「Kokoro」：呼叫 speech/kokoro/make_audio.py（Python），把 script.json 做成 full.mp3 與 timing.json。
// Python 與模型的準備見 speech/kokoro/README.md。
import { spawnSync } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
export const KOKORO_DIR = resolve(here, "../../../speech/kokoro");

export function createKokoroProvider({ python = process.env.QG_PYTHON ?? "python3", spawn = spawnSync, engineDir = KOKORO_DIR } = {}) {
  return {
    name: "kokoro",
    async synthesize({ setDir, outDir, pauseSeconds = 20, checkSeconds = 30, scenario, asr = false }) {
      const args = ["make_audio.py", resolve(setDir), resolve(outDir), "--pause", String(pauseSeconds), "--check", String(checkSeconds)];
      if (!asr) args.push("--no-asr");
      if (scenario) args.push("--scenario", scenario);
      const res = spawn(python, args, { cwd: engineDir, encoding: "utf8" });
      if (res.error) throw new Error(`無法執行 ${python}：${res.error.message}（可用環境變數 QG_PYTHON 指定 Python）`);
      if (res.status !== 0) throw new Error(`Kokoro 合成失敗（結束碼 ${res.status}）：${(res.stderr || res.stdout || "").trim().split("\n").slice(-3).join(" / ")}`);
      return { audioPath: join(resolve(outDir), "full.mp3"), timingPath: join(resolve(outDir), "timing.json"), log: res.stdout };
    },
  };
}
