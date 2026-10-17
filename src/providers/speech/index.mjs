// 語音提供者：負責「逐字稿 → 錄音檔與時間軸」。要換成別的 TTS，照下面的介面新增一個檔案、登記在這裡即可。
//
//   provider.name
//   provider.synthesize({ setDir, outDir, pauseSeconds, checkSeconds, scenario, asr })
//     讀 setDir 裡的 script.json 與 paper.json，把 full.mp3 與 timing.json 寫進 outDir
//     → { audioPath, timingPath, log? }
//
// timing.json 的格式是提供者之間共同的契約：{ set_id, total_seconds, events: [announce | pause | turn] }，見 docs/spec.md。
import { createKokoroProvider } from "./kokoro.mjs";

export const speechProviders = { kokoro: createKokoroProvider };

export function getSpeechProvider(name = "kokoro", options = {}) {
  const make = speechProviders[name];
  if (!make) throw new Error(`沒有這個語音提供者：${name}（可用：${Object.keys(speechProviders).join("、")}）`);
  return make(options);
}
