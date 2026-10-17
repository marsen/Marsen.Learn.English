// 步驟：blind-compare（程式）— 盲答比對
// 讀：plan.json、check.json　寫：警示數登記進 meta.json
// 規則 B1：盲答與標準答案不符或沒答；B2：列出備選且備選不是同義寫法；B3：信心 low。盲答只當警示。
import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { readSet } from "../core/meta.mjs";

import { matchesAnswer } from "../core/answer.mjs";

// 盲答只是警示，不是裁決：不一致或有備選答案，都要人工判斷。
export function compareBlind({ plan, check }) {
  const issues = [];
  const byId = new Map((check.answers ?? []).map((a) => [a.question_id, a]));
  for (const a of plan.answers) {
    const b = byId.get(a.question_id);
    if (!b) { issues.push({ rule: "B1", level: "warn", question_id: a.question_id, message: "盲答沒有回答這一題" }); continue; }
    if (!matchesAnswer(a.answer_policy, b.answer ?? "", a)) {
      issues.push({ rule: "B1", level: "warn", question_id: a.question_id, message: `盲答寫「${b.answer}」，標準答案是「${a.answer}」（${a.trap}）` });
    }
    // 只是寫法不同、比對規則本來就判對的備選，不算歧義
    const real = (b.alternatives ?? []).filter((x) => !matchesAnswer(a.answer_policy, x, a));
    if (real.length) {
      issues.push({ rule: "B2", level: "warn", question_id: a.question_id, message: `盲答認為還有可能的答案：${real.join("、")}` });
    }
    if (b.confidence === "low") issues.push({ rule: "B3", level: "warn", question_id: a.question_id, message: "盲答信心低" });
  }
  return { ok: issues.length === 0, issues };
}

export default {
  name: "blind-compare",
  kind: "program",
  needs: ["plan.json", "check.json"],
  produces: [],
  run({ args }) {
    const dir = resolve(args[0]);
    const load = (n) => JSON.parse(readFileSync(join(dir, n), "utf8"));
    const result = compareBlind({ plan: load("plan.json"), check: load("check.json") });
    const lines = result.issues.map((i) => `警示  ${i.rule} ${i.question_id}  ${i.message}`);
    lines.push(result.ok ? "盲答與標準答案完全一致，沒有警示" : `共 ${result.issues.length} 項警示，需要人工判斷`);
    return {
      dir, stdout: lines.join("\n"),
      // 把警示數記進盲答階段；check 檔不存在時不保留 check 指紋
      patch: (meta, set) => {
        if (!meta.stages.blind) return;
        meta.stages.blind.warnings = result.issues.length;
        meta.stages.blind.from = { ...meta.stages.blind.from, check: readSet(dir).check ? meta.stages.blind.from.check : null };
      },
    };
  },
};
