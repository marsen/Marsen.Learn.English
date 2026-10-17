// 打包：把一套審過、有錄音的題組變成兩個檔案，交給下游（網站的發佈工具）使用：
//   <out>/<set_id>/set.json    結構檔：題目卷、標準答案、時間軸（不含逐字稿）、來源紀錄
//   <out>/<set_id>/audio.mp3   錄音
// 規則：驗證要是最新且通過；有 audio/full.mp3 與 timing.json，且時間軸的每一輪都對得上逐字稿；
//       沒審稿預設不能打包，要明確加 allowUnreviewed。
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { StepError } from "../core/errors.mjs";
import { checkChain, hasMeta, loadMeta, readSet } from "../core/meta.mjs";
import { GENERATOR_VERSION } from "../core/artifact.mjs";

export const BUNDLE_SCHEMA_VERSION = 1;
const readJson = (p) => JSON.parse(readFileSync(p, "utf8"));
const pick = (obj, keys) => Object.fromEntries(keys.filter((k) => obj?.[k] !== undefined).map((k) => [k, obj[k]]));

// 時間軸只留頁面需要的欄位：不帶逐字稿文字與說話者。
export function sanitizeTiming(timing) {
  return {
    set_id: timing.set_id,
    total_seconds: timing.total_seconds,
    events: timing.events.map((e) => pick(e, ["type", "id", "start", "end", "questions", "seconds", "group"])),
  };
}

export function prepareBundle({ dir, content, allowUnreviewed = false }) {
  const problems = [];
  const warnings = [];
  for (const f of ["meta.json", "paper.json", "plan.json", "script.json", "audio/full.mp3", "audio/timing.json"]) {
    if (!existsSync(join(dir, f))) problems.push(`缺少 ${f}`);
  }
  if (problems.length) return { ok: false, problems, warnings };

  const meta = loadMeta(dir);
  const chain = checkChain(meta, readSet(dir), content);
  const st = Object.fromEntries(chain.map((o) => [o.stage, o]));
  if (st.validate.state !== "ok") problems.push(`驗證不是最新且通過（${st.validate.state}${st.validate.reason ? "：" + st.validate.reason : ""}）`);
  if (st.review.state !== "ok") {
    if (allowUnreviewed) warnings.push(`還沒審稿（${st.review.state}），依 allowUnreviewed 繼續`);
    else problems.push(`還沒審稿（${st.review.state}${st.review.reason ? "：" + st.review.reason : ""}）。要打包未審稿的題組請明確加 --allow-unreviewed`);
  }

  const script = readJson(join(dir, "script.json"));
  const timing = readJson(join(dir, "audio/timing.json"));
  if (timing.set_id !== meta.set_id) problems.push(`時間軸的題組是 ${timing.set_id}，不是 ${meta.set_id}`);
  const spoken = timing.events.filter((e) => e.type === "turn").map((e) => e.text);
  const wanted = script.turns.map((t) => t.text);
  if (spoken.length !== wanted.length || spoken.some((t, i) => t !== wanted[i])) problems.push("錄音與逐字稿對不上（逐字稿改過就要重做錄音）");
  const audio = readFileSync(join(dir, "audio/full.mp3"));
  if (audio.length < 10_000) problems.push("錄音檔太小，可能是壞的");
  if (problems.length) return { ok: false, problems, warnings };

  const paper = readJson(join(dir, "paper.json"));
  const plan = readJson(join(dir, "plan.json"));
  const stages = meta.stages ?? {};
  const setJson = {
    schema_version: BUNDLE_SCHEMA_VERSION,
    set_id: meta.set_id,
    title: paper.title,
    topic: plan.topic,
    question_count: plan.answers.length,
    paper,
    answers: plan,
    timing: sanitizeTiming(timing),
    audio: { file: "audio.mp3", bytes: audio.length, sha256: createHash("sha256").update(audio).digest("hex"), seconds: timing.total_seconds },
    provenance: {
      generator_version: GENERATOR_VERSION,
      plan: pick(stages.plan, ["model", "mode", "at"]),
      script: pick(stages.script, ["model", "mode", "at"]),
      blind: pick(stages.blind, ["model", "mode", "warnings", "at"]),
      validate: pick(stages.validate, ["ok", "block", "warn", "at"]),
      review: stages.review ? pick(stages.review, ["by", "at"]) : null,
    },
  };
  return { ok: true, problems, warnings, setJson, audio };
}

export function writeBundle({ prep, outDir }) {
  const dir = join(outDir, prep.setJson.set_id);
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, "set.json"), JSON.stringify(prep.setJson, null, 2) + "\n");
  writeFileSync(join(dir, "audio.mp3"), prep.audio);
  return { dir, setJson: join(dir, "set.json"), audio: join(dir, "audio.mp3") };
}

// 讀回打包好的題組並檢查完整性（給下游發佈工具用）：兩個檔案都在、錄音的雜湊與大小對得上。
export function readBundle(dir) {
  const setPath = join(dir, "set.json");
  if (!existsSync(setPath)) throw new Error(`缺少 ${setPath}`);
  const setJson = readJson(setPath);
  if (setJson.schema_version !== BUNDLE_SCHEMA_VERSION) throw new Error(`不支援的 schema_version：${setJson.schema_version}`);
  const audioPath = join(dir, setJson.audio.file);
  if (!existsSync(audioPath)) throw new Error(`缺少 ${audioPath}`);
  const audio = readFileSync(audioPath);
  if (audio.length !== setJson.audio.bytes || createHash("sha256").update(audio).digest("hex") !== setJson.audio.sha256) throw new Error("錄音檔與 set.json 記載的不一致");
  return { setJson, audio };
}

export default {
  name: "bundle",
  kind: "program",
  needs: ["meta.json", "paper.json", "plan.json", "script.json", "audio/full.mp3", "audio/timing.json"],
  produces: ["<out>/<set_id>/set.json", "<out>/<set_id>/audio.mp3"],
  run({ args, flags, content }) {
    const dir = resolve(args[0] ?? ".");
    if (!flags.out) throw new StepError("用法：bundle <set 資料夾> --out <輸出資料夾> [--allow-unreviewed]", 2);
    const prep = prepareBundle({ dir, content, allowUnreviewed: flags["allow-unreviewed"] === true });
    if (!prep.ok) throw new StepError([...prep.warnings.map((w) => `注意：${w}`), ...prep.problems.map((p) => `不能打包：${p}`)].join("\n"), 1);
    const w = writeBundle({ prep, outDir: resolve(flags.out) });
    return {
      stderr: prep.warnings.map((x) => `注意：${x}`),
      stdout: `${prep.setJson.set_id}「${prep.setJson.title}」${prep.setJson.question_count} 題，錄音 ${(prep.audio.length / 1e6).toFixed(1)} MB\n  ${w.setJson}\n  ${w.audio}`,
    };
  },
};
