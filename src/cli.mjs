#!/usr/bin/env node
import { readFileSync, writeFileSync, mkdirSync, readdirSync, existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { draw, DrawError } from "./core/draw.mjs";
import { validate } from "./core/validate.mjs";
import { buildPaper } from "./core/paper.mjs";
import { renderPreview } from "./core/preview.mjs";
import { AssembleError } from "./core/assemble.mjs";
import { buildPrompt, applyResponse, runTextStep, RetryLimitError, PROMPT_KINDS } from "./pipeline.mjs";
import { getTextProvider } from "./providers/text/index.mjs";
import { getSpeechProvider } from "./providers/speech/index.mjs";
import { prepareBundle, writeBundle } from "./bundle.mjs";
import { compareBlind } from "./core/blind.mjs";
import { basename } from "node:path";
import { newMeta, stamp, saveMeta, loadMeta, hasMeta, readSet, checkChain, accept } from "./core/meta.mjs";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const readJson = (p) => JSON.parse(readFileSync(p, "utf8"));
export function loadContent() {
  const dir = join(root, "data/topics");
  return {
    topics: readdirSync(dir).filter((f) => f.endsWith(".json")).map((f) => readJson(join(dir, f))),
    recipes: readJson(join(root, "data/recipes/section1.json")),
    profile: readJson(join(root, "config/exam-profile.json")),
  };
}

const [cmd, ...rest] = process.argv.slice(2);
const flag = (name, d) => { const i = rest.indexOf(`--${name}`); return i >= 0 ? rest[i + 1] : d; };

if (cmd === "draw") {
  const seed = Number(flag("seed", Date.now() % 2 ** 31));
  const all = loadContent();
  const { recipes, profile } = all;
  const topics = flag("topic") ? all.topics.filter((t) => t.id === flag("topic")) : all.topics;
  if (!topics.length) { console.error(`沒有這個主題：${flag("topic")}`); process.exit(2); }
  try {
    const skeleton = draw({ seed, topics, recipes, profile, variantId: flag("variant"), previousRecipe: flag("previous-recipe", null) });
    const out = flag("out");
    if (out) {
      mkdirSync(out, { recursive: true });
      const topic = topics.find((t) => t.id === skeleton.topic);
      const paper = buildPaper({ topic, skeleton });
      writeFileSync(join(out, "skeleton.json"), JSON.stringify(skeleton, null, 2) + "\n");
      writeFileSync(join(out, "paper.json"), JSON.stringify(paper, null, 2) + "\n");
      writeFileSync(join(out, "preview.html"), renderPreview({ paper, skeleton }));
      const set = readSet(out);
      const meta = newMeta({ dir: resolve(out), skeleton });
      stamp(meta, set, "skeleton");
      stamp(meta, set, "paper");
      saveMeta(out, meta, set);
      console.error(`已寫入 ${out}/skeleton.json、paper.json、preview.html、meta.json`);
    }
    console.log(JSON.stringify(skeleton, null, 2));
  } catch (e) {
    if (e instanceof DrawError) { console.error(`${e.code}: ${e.message}`); process.exit(2); }
    throw e;
  }
} else if (cmd === "paper") {
  const dir = resolve(rest[0]);
  const { topics } = loadContent();
  const plan = readJson(join(dir, "plan.json"));
  const topic = topics.find((t) => t.id === plan.topic);
  const paper = buildPaper({ topic, plan });
  writeFileSync(join(dir, "paper.json"), JSON.stringify(paper, null, 2) + "\n");
  if (hasMeta(dir)) { const meta = loadMeta(dir); const set = readSet(dir); stamp(meta, set, "paper"); saveMeta(dir, meta, set); }
  console.log(JSON.stringify(paper, null, 2));
} else if (cmd === "preview") {
  const dir = resolve(rest[0]);
  const load = (n) => (existsSync(join(dir, n)) ? readJson(join(dir, n)) : undefined);
  const { topics } = loadContent();
  const skeleton = load("skeleton.json");
  const paper = load("paper.json") ?? buildPaper({ topic: topics.find((t) => t.id === skeleton.topic), skeleton });
  writeFileSync(join(dir, "preview.html"), renderPreview({ paper, skeleton, plan: load("plan.json"), script: load("script.json") }));
  console.log(`已寫入 ${join(dir, "preview.html")}`);
} else if (cmd === "prompt") {
  // 人工模式：印出 prompt，交給 AI（最好是全新的對話），把回覆存成檔案，再用 assemble 組回去。
  const [kind, d] = rest;
  if (!PROMPT_KINDS.includes(kind)) { console.error("用法：prompt plan|script|blind <set 資料夾> [--out 檔案]"); process.exit(2); }
  const text = buildPrompt({ kind, dir: resolve(d), content: loadContent() });
  const out = flag("out");
  if (out) { writeFileSync(out, text); console.error(`已寫入 ${out}`); } else process.stdout.write(text);
} else if (cmd === "assemble") {
  const [kind, d, file] = rest;
  const dir = resolve(d);
  if (!["plan", "script", "check"].includes(kind)) { console.error("用法：assemble plan|script|check <set 資料夾> <AI 回覆.json> [--model 名稱] [--force]"); process.exit(2); }
  try {
    const out = applyResponse({ dir, kind, input: readJson(resolve(file)), model: flag("model", "unspecified"), mode: "manual", force: rest.includes("--force") });
    console.log(`已寫入 ${out}`);
  } catch (e) {
    if (e instanceof RetryLimitError) { console.error(e.message); process.exit(1); }
    if (e instanceof AssembleError) { console.error(`組裝失敗：${e.message}`); process.exit(1); }
    throw e;
  }
} else if (cmd === "generate") {
  // 透過「文字提供者」跑一步（預設 manual：寫出 prompt，等人貼回覆後再跑一次）。
  const [kind, d] = rest;
  if (!PROMPT_KINDS.includes(kind) || !d) { console.error("用法：generate plan|script|blind <set 資料夾> [--text manual] [--model 名稱] [--force]"); process.exit(2); }
  try {
    const provider = getTextProvider(flag("text", "manual"));
    const out = await runTextStep({ provider, kind, dir: resolve(d), content: loadContent(), model: flag("model"), force: rest.includes("--force") });
    console.log(out.status === "pending" ? out.instructions : `已寫入 ${out.file}（${out.provider}）`);
    process.exit(out.status === "pending" ? 3 : 0);
  } catch (e) {
    if (e instanceof RetryLimitError) { console.error(e.message); process.exit(1); }
    if (e instanceof AssembleError) { console.error(`組裝失敗：${e.message}`); process.exit(1); }
    throw e;
  }
} else if (cmd === "speak") {
  const dir = resolve(rest[0] ?? ".");
  const provider = getSpeechProvider(flag("speech", "kokoro"));
  const out = await provider.synthesize({ setDir: dir, outDir: join(dir, "audio"), pauseSeconds: Number(flag("pause", 20)), checkSeconds: Number(flag("check", 30)), scenario: flag("scenario"), asr: rest.includes("--asr") });
  console.log(`已寫入 ${out.audioPath}、${out.timingPath}`);
} else if (cmd === "blind") {
  const dir = resolve(rest[0]);
  const result = compareBlind({ plan: readJson(join(dir, "plan.json")), check: readJson(join(dir, "check.json")) });
  for (const i of result.issues) console.log(`警示  ${i.rule} ${i.question_id}  ${i.message}`);
  console.log(result.ok ? "盲答與標準答案完全一致，沒有警示" : `共 ${result.issues.length} 項警示，需要人工判斷`);
  if (hasMeta(dir)) {
    const meta = loadMeta(dir); const set = readSet(dir);
    if (meta.stages.blind) { meta.stages.blind.warnings = result.issues.length; meta.stages.blind.from = { ...meta.stages.blind.from, check: readSet(dir).check ? meta.stages.blind.from.check : null }; saveMeta(dir, meta, set); }
  }
} else if (cmd === "validate") {
  const dir = resolve(rest[0] ?? ".");
  const { topics, recipes, profile } = loadContent();
  const load = (n) => readJson(join(dir, n));
  const skeleton = load("skeleton.json");
  const topic = topics.find((t) => t.id === skeleton.topic);
  const result = validate({ skeleton, plan: load("plan.json"), script: load("script.json"), paper: load("paper.json"), topic, recipes, profile });
  for (const i of result.issues) console.log(`${i.level === "block" ? "擋" : "警示"}  ${i.rule}${i.question_id ? " " + i.question_id : ""}  ${i.message}`);
  console.log(result.ok ? "通過（沒有「擋」級問題）" : "未通過");
  if (hasMeta(dir)) {
    const meta = loadMeta(dir); const set = readSet(dir);
    stamp(meta, set, "validate", { ok: result.ok, block: result.issues.filter((i) => i.level === "block").length, warn: result.issues.filter((i) => i.level !== "block").length });
    saveMeta(dir, meta, set);
  }
  process.exit(result.ok ? 0 : 1);
} else if (cmd === "bundle") {
  const dir = resolve(rest[0] ?? ".");
  const outDir = flag("out");
  if (!outDir) { console.error("用法：bundle <set 資料夾> --out <輸出資料夾> [--allow-unreviewed]"); process.exit(2); }
  const prep = prepareBundle({ dir, content: loadContent(), allowUnreviewed: rest.includes("--allow-unreviewed") });
  for (const w of prep.warnings) console.error(`注意：${w}`);
  if (!prep.ok) { for (const p of prep.problems) console.error(`不能打包：${p}`); process.exit(1); }
  const w = writeBundle({ prep, outDir: resolve(outDir) });
  console.log(`${prep.setJson.set_id}「${prep.setJson.title}」${prep.setJson.question_count} 題，錄音 ${(prep.audio.length / 1e6).toFixed(1)} MB\n  ${w.setJson}\n  ${w.audio}`);
} else if (cmd === "status") {
  const dir = resolve(rest[0]);
  if (!hasMeta(dir)) { console.error("沒有 meta.json（用 stamp 補登記）"); process.exit(2); }
  const meta = loadMeta(dir);
  const all = loadContent();
  const chain = checkChain(meta, readSet(dir), all);
  const mark = { ok: "最新", stale: "過期", missing: "尚無", failed: "未過", warned: "有警示" };
  console.log(`${meta.set_id}  狀態：${saveMeta(dir, meta, readSet(dir), new Date(), all).status}  重寫次數 plan ${meta.retries.plan} / script ${meta.retries.script}`);
  for (const o of chain) {
    const s = meta.stages[o.stage];
    console.log(`  ${o.stage.padEnd(9)} ${mark[o.state].padEnd(4)} ${o.reason}${s?.model ? `  [${s.model}]` : ""}${s?.edits?.length ? `  手動修改 ${s.edits.length} 次` : ""}`);
  }
} else if (cmd === "accept") {
  const [d, stage] = rest;
  const dir = resolve(d); const note = flag("note", "");
  if (!note) { console.error("用法：accept <set 資料夾> skeleton|plan|script --note \"改了什麼\""); process.exit(2); }
  const meta = loadMeta(dir); const set = readSet(dir);
  accept(meta, set, stage, note, new Date(), loadContent()); saveMeta(dir, meta, set);
  console.log(`已重新認可 ${stage}，下游階段會標為過期，需要重跑`);
} else if (cmd === "review") {
  const dir = resolve(rest[0]); const by = flag("by", "");
  if (!by) { console.error("用法：review <set 資料夾> --by 姓名"); process.exit(2); }
  const meta = loadMeta(dir); const set = readSet(dir);
  const chain = checkChain(meta, set, loadContent());
  const st = Object.fromEntries(chain.map((o) => [o.stage, o.state]));
  if (st.validate !== "ok" || !["ok", "warned"].includes(st.blind)) { console.error("驗證與盲答必須是最新且通過（盲答可有警示）才能審核，先跑 status 看哪裡過期"); process.exit(1); }
  stamp(meta, set, "review", { by }); saveMeta(dir, meta, set);
  console.log(`已登記 ${by} 審核`);
} else if (cmd === "stamp") {
  // 補登記：給沒有 meta.json 的舊題組。prompt 版本記為「未記錄」，因為當時用的版本已無從考證。
  const dir = resolve(rest[0]); const model = flag("model", "unspecified");
  const { topics, recipes, profile } = loadContent();
  const set = readSet(dir);
  const meta = newMeta({ dir, skeleton: set.skeleton });
  const extra = { model, mode: "backfilled" };
  stamp(meta, set, "skeleton"); stamp(meta, set, "paper");
  for (const st of ["plan", "script"]) if (set[st]) { stamp(meta, set, st, extra); meta.stages[st].prompt = null; }
  if (set.plan && set.script) {
    const topic = topics.find((t) => t.id === set.skeleton.topic);
    const r = validate({ skeleton: set.skeleton, plan: set.plan, script: set.script, paper: set.paper, topic, recipes, profile });
    stamp(meta, set, "validate", { ok: r.ok, block: r.issues.filter((i) => i.level === "block").length, warn: r.issues.filter((i) => i.level !== "block").length });
    if (set.check) {
      const b = compareBlind({ plan: set.plan, check: set.check });
      stamp(meta, set, "blind", { ...extra, warnings: b.issues.length }); meta.stages.blind.prompt = null;
    }
  }
  saveMeta(dir, meta, set);
  console.log(`已補登記 ${dir}/meta.json`);
} else {
  console.log("用法：\n  node src/cli.mjs draw --seed 42 [--topic library-card] [--variant student] [--out sets/<id>]\n  node src/cli.mjs paper <set 資料夾>\n  node src/cli.mjs preview <set 資料夾>   產生 preview.html\n  node src/cli.mjs prompt plan|script|blind <set 資料夾>   印出給 AI 的 prompt\n  node src/cli.mjs assemble plan|script|check <set 資料夾> <AI 回覆.json>\n  node src/cli.mjs generate plan|script|blind <set 資料夾> [--text manual]   透過文字提供者跑一步\n  node src/cli.mjs speak <set 資料夾> [--speech kokoro] [--pause 20]   產生 audio/full.mp3 與 timing.json\n  node src/cli.mjs bundle <set 資料夾> --out <資料夾> [--allow-unreviewed]   輸出 set.json + audio.mp3\n  node src/cli.mjs blind <set 資料夾>   盲答與標準答案比對\n  node src/cli.mjs validate <set 資料夾>\n  node src/cli.mjs status <set 資料夾>   看整條指紋鏈哪裡過期\n  node src/cli.mjs accept <set 資料夾> skeleton|plan|script --note \"改了什麼\"   手動改檔後重新認可\n  node src/cli.mjs review <set 資料夾> --by 姓名   人工審核\n  node src/cli.mjs stamp <set 資料夾> [--model 名稱]   給舊題組補 meta.json");
}
