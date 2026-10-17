// 文字提供者：負責「給 prompt、拿回 JSON」。要換成呼叫 API 的實作，照下面的介面新增一個檔案、登記在這裡即可。
//
//   provider.name                                    字串，會記進題組的 meta（mode）
//   provider.generate({ kind, prompt, dir })         kind：plan | script | blind
//     → { status: "done", data, model? }             data 是已解析的 JSON
//     → { status: "pending", instructions, ... }     還需要人做事（人工模式）
import { createManualProvider } from "./manual.mjs";

export const textProviders = { manual: createManualProvider };

export function getTextProvider(name = "manual", options = {}) {
  const make = textProviders[name];
  if (!make) throw new Error(`沒有這個文字提供者：${name}（可用：${Object.keys(textProviders).join("、")}）`);
  return make(options);
}
