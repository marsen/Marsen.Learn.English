// 指令：preview、status、accept、stamp — 查看與維護題組，不屬於流程步驟
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { StepError } from "../core/errors.mjs";
import { renderPreview } from "../core/preview.mjs";
import { accept as acceptStage, checkChain, hasMeta, loadMeta, newMeta, readSet, saveMeta, stamp } from "../core/meta.mjs";
import { buildPaper } from "../steps/paper.mjs";
import { validate } from "../steps/validate.mjs";
import { compareBlind } from "../steps/blind-compare.mjs";

const readJson = (p) => JSON.parse(readFileSync(p, "utf8"));

// 產生 preview.html：把目前有的檔案畫成一頁，隨時可以看中間產出
export const preview = {
  name: "preview", kind: "command",
  run({ args, content }) {
    const dir = resolve(args[0]);
    const load = (n) => (existsSync(join(dir, n)) ? readJson(join(dir, n)) : undefined);
    const skeleton = load("skeleton.json");
    const paper = load("paper.json") ?? buildPaper({ topic: content.topics.find((t) => t.id === skeleton.topic), skeleton });
    writeFileSync(join(dir, "preview.html"), renderPreview({ paper, skeleton, plan: load("plan.json"), script: load("script.json") }));
    return { stdout: `已寫入 ${join(dir, "preview.html")}` };
  },
};

// 看整條指紋鏈：哪個階段最新、過期、缺少、有警示
export const status = {
  name: "status", kind: "command",
  run({ args, content }) {
    const dir = resolve(args[0]);
    if (!hasMeta(dir)) throw new StepError("沒有 meta.json（用 stamp 補登記）", 2);
    const meta = loadMeta(dir);
    const chain = checkChain(meta, readSet(dir), content);
    const mark = { ok: "最新", stale: "過期", missing: "尚無", failed: "未過", warned: "有警示" };
    const lines = [`${meta.set_id}  狀態：${saveMeta(dir, meta, readSet(dir), new Date(), content).status}  重寫次數 plan ${meta.retries.plan} / script ${meta.retries.script}`];
    for (const o of chain) {
      const s = meta.stages[o.stage];
      lines.push(`  ${o.stage.padEnd(9)} ${mark[o.state].padEnd(4)} ${o.reason}${s?.model ? `  [${s.model}]` : ""}${s?.edits?.length ? `  手動修改 ${s.edits.length} 次` : ""}`);
    }
    return { stdout: lines.join("\n") };
  },
};

// 手動改了某階段的檔案後，用 accept 重新認可並留下修改記錄；下游階段會標過期
export const accept = {
  name: "accept", kind: "command",
  run({ args, flags, content }) {
    const [d, stage] = args;
    const note = typeof flags.note === "string" ? flags.note : "";
    if (!d || !stage || !note) throw new StepError('用法：accept <set 資料夾> skeleton|plan|script --note "改了什麼"', 2);
    const dir = resolve(d);
    const meta = loadMeta(dir); const set = readSet(dir);
    acceptStage(meta, set, stage, note, new Date(), content); saveMeta(dir, meta, set);
    return { stdout: `已重新認可 ${stage}，下游階段會標為過期，需要重跑` };
  },
};

// 給沒有 meta.json 的舊題組補登記。prompt 版本記為「未記錄」，因為當時用的版本已無從考證。
export const stampCmd = {
  name: "stamp", kind: "command",
  run({ args, flags, content }) {
    const dir = resolve(args[0]); const model = typeof flags.model === "string" ? flags.model : "unspecified";
    const { topics, recipes, profile } = content;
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
    return { stdout: `已補登記 ${dir}/meta.json` };
  },
};
