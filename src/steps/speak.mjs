// 步驟：speak（語音提供者）— 合成錄音與時間軸
// 讀：script.json、paper.json　寫：audio/full.mp3、audio/timing.json
// 實際合成交給語音提供者（providers/speech/）；這裡只負責轉交參數。
import { join, resolve } from "node:path";
import { getSpeechProvider } from "../providers/speech/index.mjs";

export default {
  name: "speak",
  kind: "provider",
  needs: ["script.json", "paper.json"],
  produces: ["audio/full.mp3", "audio/timing.json"],
  async run({ args, flags }) {
    const dir = resolve(args[0] ?? ".");
    const provider = getSpeechProvider(flags.speech ?? "kokoro");
    const out = await provider.synthesize({
      setDir: dir, outDir: join(dir, "audio"),
      pauseSeconds: Number(flags.pause ?? 20), checkSeconds: Number(flags.check ?? 30),
      scenario: flags.scenario, asr: flags.asr === true,
    });
    return { dir, stdout: `已寫入 ${out.audioPath}、${out.timingPath}` };
  },
};
