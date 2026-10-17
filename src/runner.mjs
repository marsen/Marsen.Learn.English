// 步驟的共通執行流程：呼叫步驟的 run，再統一做寫檔、登記指紋鏈、輸出訊息。
// 步驟的 run 回傳一個結果物件（全部欄位都可省略）：
//   dir         要寫入的題組資料夾（絕對路徑）
//   files       { 檔名: 物件或字串 }，物件會存成 JSON
//   createMeta  { skeleton, stages }  新建 meta.json 並登記這些階段（只有 draw 用）
//   stamps      [{ stage, extra }]    登記到 meta.json 的階段
//   patch       (meta, set) => void   登記之後對 meta 做額外修改
//   stdout／stderr  要印出的訊息；exitCode  結束碼（預設 0）
// 預期內的失敗丟 StepError（訊息印到 stderr，以它的 exitCode 結束）。
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { StepError } from "./core/errors.mjs";
import { hasMeta, loadMeta, newMeta, readSet, saveMeta, stamp } from "./core/meta.mjs";

export async function runStep(step, ctx) {
  let r;
  try {
    r = (await step.run(ctx)) ?? {};
  } catch (e) {
    if (e instanceof StepError) { console.error(e.message); return e.exitCode; }
    throw e;
  }
  const { dir } = r;
  if (r.files) {
    mkdirSync(dir, { recursive: true });
    for (const [name, v] of Object.entries(r.files)) {
      writeFileSync(join(dir, name), typeof v === "string" ? v : JSON.stringify(v, null, 2) + "\n");
    }
  }
  if (r.createMeta) {
    const set = readSet(dir);
    const meta = newMeta({ dir, skeleton: r.createMeta.skeleton });
    for (const stage of r.createMeta.stages) stamp(meta, set, stage);
    saveMeta(dir, meta, set);
  } else if ((r.stamps || r.patch) && hasMeta(dir)) {
    const meta = loadMeta(dir);
    const set = readSet(dir);
    for (const s of r.stamps ?? []) stamp(meta, set, s.stage, s.extra ?? {});
    r.patch?.(meta, set);
    saveMeta(dir, meta, set);
  }
  for (const m of r.stderr ?? []) console.error(m);
  if (r.stdout) console.log(r.stdout);
  return r.exitCode ?? 0;
}
