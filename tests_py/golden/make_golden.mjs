// 用 Node 版產生「基準資料」：同樣的輸入，Python 版必須得到同樣的輸出。
// 用法：node tests_py/golden/make_golden.mjs   （只在 Node 版還在的時候需要；產出已進版控）
// 環境變數 GOLDEN_SETS=1：另外把本機 sets/ 的題組也納入（內容屬私有，輸出請放 GOLDEN_OUT 指定的不進版控資料夾）。
// 每個 *.json 的結構都是 { cases: [{ id, input, output }] }，Python 測試讀入後逐一比對。
import { readFileSync, readdirSync, existsSync, writeFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { loadContent } from "../../src/content.mjs";
import { createRng } from "../../src/core/lib/prng.mjs";
import { hashOf, makeArtifactInfo } from "../../src/core/artifact.mjs";
import { matchesAnswer, findInText, findSpelled, findDates, parseDate, numberWordToDigits } from "../../src/core/answer.mjs";
import { normalize } from "../../src/core/normalize.mjs";
import { grade, gradeAnswers } from "../../src/core/grade.mjs";
import { checkChain, deriveStatus, promptHash, newMeta, stamp } from "../../src/core/meta.mjs";
import { renderPreview } from "../../src/core/preview.mjs";
import { draw, drawFromTopic } from "../../src/steps/draw.mjs";
import { buildPaper } from "../../src/steps/paper.mjs";
import { buildPlanPrompt, assemblePlan } from "../../src/steps/plan/index.mjs";
import { buildScriptPrompt, assembleScript } from "../../src/steps/script/index.mjs";
import { buildBlindPrompt } from "../../src/steps/blind/index.mjs";
import { validate } from "../../src/steps/validate.mjs";
import { compareBlind } from "../../src/steps/blind-compare.mjs";
import { sanitizeTiming } from "../../src/steps/bundle.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "../..");
const read = (p) => JSON.parse(readFileSync(p, "utf8"));
const content = loadContent();
const OUT = process.env.GOLDEN_OUT ?? here;
const out = (name, cases) => writeFileSync(join(OUT, `${name}.json`), JSON.stringify({ cases }));
const attempt = (fn) => { try { return { value: fn() }; } catch (e) { return { error: String(e.message) }; } };
const clone = (x) => JSON.parse(JSON.stringify(x));

// ---- 基底題組：fixtures 與本機 sets/ 裡檔案齊全的 ----
const bases = [];
const addBase = (id, dir) => {
  const need = ["skeleton.json", "plan.json", "script.json", "paper.json"];
  if (!need.every((f) => existsSync(join(dir, f)))) return;
  const b = { id, skeleton: read(join(dir, "skeleton.json")), plan: read(join(dir, "plan.json")), script: read(join(dir, "script.json")), paper: read(join(dir, "paper.json")) };
  if (existsSync(join(dir, "check.json"))) b.check = read(join(dir, "check.json"));
  if (existsSync(join(dir, "meta.json"))) b.meta = read(join(dir, "meta.json"));
  bases.push(b);
};
for (const f of ["good-0001", "set-sample"]) addBase(`fixture:${f}`, join(root, "tests/fixtures", f));
if (process.env.GOLDEN_SETS && existsSync(join(root, "sets"))) for (const d of readdirSync(join(root, "sets")).sort()) addBase(`sets:${d}`, join(root, "sets", d));
const topicOf = (b) => content.topics.find((t) => t.id === b.skeleton.topic);

// ---- 1. prng ----
{
  const cases = [];
  for (const seed of [0, 1, 42, 12345, 2 ** 31 - 1, 4294967295, 20261017]) {
    const r = createRng(seed);
    const nexts = Array.from({ length: 30 }, () => r.next());
    const r2 = createRng(seed);
    const ints = Array.from({ length: 10 }, () => r2.int(7));
    const r3 = createRng(seed);
    cases.push({ id: `prng:${seed}`, input: { seed }, output: { nexts, ints, shuffle: r3.shuffle([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]), pick: r3.pick(["a", "b", "c", "d"]) } });
  }
  out("prng", cases);
}

// ---- 2. hash ----
{
  const values = [
    "plain", "中文與 emoji 😀", "line\nbreak\ttab\"quote\\back", "\u0001\u001f", 0, 1, -7, 3.5, 0.15, 100, true, false, null,
    [], {}, [1, "a", null, [2, 3]], { b: 1, a: { d: [1, 2], c: "x" } }, { 中: 1, a: 2, Z: 3 },
    content.profile, content.recipes, ...content.topics,
  ];
  const cases = values.map((v, i) => ({ id: `hash:${i}`, input: v, output: hashOf(v) }));
  for (const b of bases) cases.push({ id: `hash:${b.id}`, input: b.plan, output: hashOf(b.plan) });
  for (const n of ["plan", "script", "blind"]) cases.push({ id: `prompt-hash:${n}`, input: n, output: promptHash(n) });
  cases.push({ id: "artifact", input: { topic: content.topics[0].id }, output: makeArtifactInfo({ topic: content.topics[0], recipes: content.recipes, profile: content.profile }) });
  out("hash", cases);
}

// ---- 3. draw ----
{
  const cases = [];
  for (const topic of content.topics) {
    for (const v of topic.variants) {
      for (let seed = 1; seed <= 25; seed++) {
        cases.push({ id: `draw-topic:${topic.id}:${v.id}:${seed}`, input: { topic: topic.id, variant: v.id, seed }, output: attempt(() => drawFromTopic({ seed, topic, recipes: content.recipes, profile: content.profile, variantId: v.id })) });
      }
    }
  }
  for (let seed = 1; seed <= 60; seed++) {
    cases.push({ id: `draw:${seed}`, input: { seed }, output: attempt(() => draw({ seed, topics: content.topics, recipes: content.recipes, profile: content.profile })) });
  }
  for (const seed of [7, 99, 20261017]) {
    cases.push({ id: `draw-prev:${seed}`, input: { seed, previousRecipe: "R1" }, output: attempt(() => draw({ seed, topics: content.topics, recipes: content.recipes, profile: content.profile, previousRecipe: "R1" })) });
  }
  cases.push({ id: "draw:unknown-variant", input: { seed: 1, variant: "nope" }, output: attempt(() => drawFromTopic({ seed: 1, topic: content.topics[0], recipes: content.recipes, profile: content.profile, variantId: "nope" })) });
  const poor = { ...content.topics[0], fields_pool: content.topics[0].fields_pool.map((f) => ({ ...f, allowed_traps: f.allowed_traps.filter((t) => t !== "spelling") })) };
  cases.push({ id: "draw:no-candidate", input: { seed: 1, poor: true }, output: attempt(() => drawFromTopic({ seed: 1, topic: poor, recipes: [content.recipes[0]], profile: content.profile, variantId: content.topics[0].variants[0].id })) });
  out("draw", cases);
}

// ---- 4. answer ----
{
  const cases = [];
  const variantsOf = (s) => [s, s.toUpperCase(), ` ${s}  `, `${s}.`, s.replace(/ /g, "-"), s.replace(/-/g, " "), s.replace(/\s+/g, ""), "", "wrong", `${s}!`, s.split(" ")[0]];
  const entries = [];
  for (const b of bases) for (const a of b.plan.answers) entries.push(a);
  const synth = [
    { answer: "14 March", accepted: ["March 14", "14th March"], answer_policy: "date_equivalence" },
    { answer: "3 June 1999", accepted: [], answer_policy: "date_equivalence" },
    { answer: "07700 900 123", accepted: [], answer_policy: "digits_only" },
    { answer: "3", accepted: ["three"], answer_policy: "number_word" },
    { answer: "Harlow Road", accepted: ["Harlow-Road"], answer_policy: "exact_word" },
    { answer: "O'Neil", accepted: [], answer_policy: "exact_word" },
  ];
  for (const e of [...entries, ...synth]) {
    for (const g of [...variantsOf(e.answer), ...(e.accepted ?? []), "14th of March", "March 14th, 1999", "3rd June", "three", "03", "ABC123", "07700-900-123"]) {
      cases.push({ id: `match:${e.answer_policy}:${e.answer}:${g}`, input: { policy: e.answer_policy, given: g, entry: e }, output: attempt(() => matchesAnswer(e.answer_policy, g, e)) });
    }
  }
  const texts = [];
  for (const b of bases) for (const t of b.script.turns) texts.push(t.text);
  texts.push("It's the 14th of March, no wait, March 3rd 1999. Phone 07700 900 123 or 07700900123. Spell it: H-A-R-L-O-W, then three, 3 and thirteen, fifty, 5-0. O'Neil lives on Harlow Road.");
  for (const e of [...entries.slice(0, 80), ...synth]) {
    for (const t of texts.slice(0, 40)) cases.push({ id: `find:${e.answer_policy}:${e.answer}`, input: { policy: e.answer_policy, entry: e, text: t }, output: attempt(() => findInText(e.answer_policy, e, t)) });
  }
  for (const t of texts) {
    cases.push({ id: "spelled", input: { text: t }, output: findSpelled(t) });
    cases.push({ id: "dates", input: { text: t }, output: findDates(t) });
  }
  for (const s of ["14 March", "March 14th", "the 3rd of June 1999", "14 March and 15 April", "nothing", " 5 may ", "14 sept", "sept 14"]) cases.push({ id: `parseDate:${s}`, input: { s }, output: parseDate(s) });
  for (const s of ["3", "03", "three", "Twenty", "21", "x", "", "  Seven "]) cases.push({ id: `nw:${s}`, input: { s }, output: numberWordToDigits(s) });
  for (const s of ["  Hello,   World!! ", "It’s", "Ｕnicode", null, undefined, 42]) cases.push({ id: `norm`, input: { s: s ?? null }, output: normalize(s) });
  for (const b of bases) {
    const ans = Object.fromEntries(b.plan.answers.map((a, i) => [a.question_id, i % 3 === 0 ? a.answer : i % 3 === 1 ? a.answer.toUpperCase() : "zzz"]));
    cases.push({ id: `grade:${b.id}`, input: { plan: b.plan, answers: ans }, output: { grade: grade(b.plan, ans), answers: gradeAnswers(b.plan, ans) } });
  }
  out("answer", cases);
}

// ---- 5. validate（含變異）----
const mutations = {
  none: () => {},
  wrong_answer: (b) => { b.plan.answers[3].answer = "zzzz qqqq"; },
  drop_wrong_value: (b) => { for (const a of b.plan.answers) delete a.wrong_value; },
  bad_quote: (b) => { b.script.evidence[1].quote = "this quote is not in the turn"; },
  cut_turns: (b) => { b.script.turns = b.script.turns.slice(2); },
  shorten: (b) => { b.script.turns = b.script.turns.map((t) => ({ ...t, text: t.text.split(" ").slice(0, 12).join(" ") + "." })); },
  drop_blank: (b) => { b.paper.rows[2].parts = b.paper.rows[2].parts.filter((p) => !p.blank); },
  change_trap: (b) => { b.skeleton.slots[0].trap = "distractor"; },
  bad_phone: (b) => { b.script.turns[1].text += " Call me on 07911 123456 or mail me at x@gmail.com."; },
  blacklist: (b) => { b.script.turns[0].text += " I am John Smith."; },
  same_answers: (b) => { const t = b.plan.answers[0].type; const same = b.plan.answers.filter((a) => a.type === t); if (same.length > 1) same[1].answer = same[0].answer; },
  long_answer: (b) => { b.plan.answers[0].answer = "one two three four"; },
  instruction: (b) => { b.paper.instruction = "Write NO MORE THAN ONE WORD for each answer."; },
  missing_field: (b) => { delete b.plan.set_id; },
  swap_order: (b) => { const e = b.script.evidence; [e[0].turn, e[1].turn] = [e[1].turn, e[0].turn]; },
  answer_visible: (b) => { b.paper.title += ` ${b.plan.answers[0].answer}`; },
  drop_evidence: (b) => { b.script.evidence.pop(); },
  extra_slot: (b) => { b.skeleton.slots.push({ ...b.skeleton.slots[0], question_id: "q11" }); },
  says_missing: (b) => { for (const r of b.paper.rows) if (r.says) r.says = [...r.says, "xylophone"]; },
};
{
  const cases = [];
  for (const b of bases) {
    for (const [name, fn] of Object.entries(mutations)) {
      const m = clone({ skeleton: b.skeleton, plan: b.plan, script: b.script, paper: b.paper });
      fn(m);
      const topic = topicOf(b);
      cases.push({ id: `validate:${b.id}:${name}`, input: { ...m, topic: topic.id }, output: attempt(() => validate({ ...m, topic, recipes: content.recipes, profile: content.profile })) });
    }
  }
  out("validate", cases);
}

// ---- 6. blind-compare ----
{
  const cases = [];
  const checks = [];
  for (const b of bases) {
    const plan = b.plan;
    const perfect = { answers: plan.answers.map((a) => ({ question_id: a.question_id, answer: a.answer, alternatives: [], confidence: "high" })) };
    const messy = { answers: plan.answers.map((a, i) => ({ question_id: a.question_id, answer: i === 1 ? "wrong" : i === 2 ? undefined : a.answer, alternatives: i === 3 ? ["other", a.answer] : i === 4 ? [(a.accepted ?? [])[0] ?? "zzz"] : [], confidence: i === 5 ? "low" : "high" })).filter((_, i) => i !== 6) };
    checks.push([b, "perfect", perfect], [b, "messy", messy]);
    if (b.check) checks.push([b, "actual", b.check]);
  }
  for (const [b, name, check] of checks) cases.push({ id: `blind:${b.id}:${name}`, input: { plan: b.plan, check: JSON.parse(JSON.stringify(check)) }, output: attempt(() => compareBlind({ plan: b.plan, check })) });
  out("blind_compare", cases);
}

// ---- 7. paper / preview / prompts / assemble ----
{
  const cases = [];
  for (const b of bases) {
    const topic = topicOf(b);
    cases.push({ id: `paper:plan:${b.id}`, input: { topic: topic.id, plan: b.plan }, output: attempt(() => buildPaper({ topic, plan: b.plan })) });
    cases.push({ id: `paper:skeleton:${b.id}`, input: { topic: topic.id, skeleton: b.skeleton }, output: attempt(() => buildPaper({ topic, skeleton: b.skeleton })) });
    const paper = buildPaper({ topic, plan: b.plan });
    cases.push({ id: `preview:skeleton:${b.id}`, input: { paper, skeleton: b.skeleton }, output: renderPreview({ paper, skeleton: b.skeleton }) });
    cases.push({ id: `preview:plan:${b.id}`, input: { paper, skeleton: b.skeleton, plan: b.plan }, output: renderPreview({ paper, skeleton: b.skeleton, plan: b.plan }) });
    cases.push({ id: `preview:full:${b.id}`, input: { paper, skeleton: b.skeleton, plan: b.plan, script: b.script }, output: renderPreview({ paper, skeleton: b.skeleton, plan: b.plan, script: b.script }) });
    cases.push({ id: `prompt:plan:${b.id}`, input: { topic: topic.id, skeleton: b.skeleton }, output: attempt(() => buildPlanPrompt({ topic, skeleton: b.skeleton, profile: content.profile })) });
    cases.push({ id: `prompt:script:${b.id}`, input: { topic: topic.id, plan: b.plan }, output: attempt(() => buildScriptPrompt({ topic, plan: b.plan, profile: content.profile })) });
    cases.push({ id: `prompt:blind:${b.id}`, input: { paper, script: b.script }, output: attempt(() => buildBlindPrompt({ paper, script: b.script })) });
    const values = { scenario: b.plan.scenario, values: b.plan.answers.map((a) => ({ question_id: a.question_id, answer: ` ${a.answer} `, accepted: a.accepted, wrong_value: a.wrong_value, note: a.note })) };
    cases.push({ id: `assemble:plan:${b.id}`, input: { skeleton: b.skeleton, values, setId: "x-0001" }, output: attempt(() => assemblePlan({ skeleton: b.skeleton, values, setId: "x-0001" })) });
    const bad = [
      { ...values, values: values.values.slice(1) },
      { ...values, values: [...values.values, values.values[0]] },
      { ...values, values: [...values.values, { question_id: "q99", answer: "x" }] },
      { ...values, values: values.values.map((v, i) => (i === 0 ? { ...v, answer: "  " } : v)) },
    ];
    bad.forEach((v, i) => cases.push({ id: `assemble:plan-bad${i}:${b.id}`, input: { skeleton: b.skeleton, values: v, setId: "x" }, output: attempt(() => assemblePlan({ skeleton: b.skeleton, values: v, setId: "x" })) }));
    cases.push({ id: `assemble:script:${b.id}`, input: { script: b.script, setId: "x" }, output: attempt(() => assembleScript({ script: b.script, setId: "x" })) });
    cases.push({ id: `assemble:script-bad:${b.id}`, input: { script: { turns: [] }, setId: "x" }, output: attempt(() => assembleScript({ script: { turns: [] }, setId: "x" })) });
  }
  const timing = { set_id: "x", total_seconds: 100.5, events: [{ type: "turn", id: "t1", start: 0, end: 5, text: "secret", speaker: "A" }, { type: "pause", id: "p1", start: 5, end: 25, seconds: 20, questions: ["q01"], group: 1 }] };
  cases.push({ id: "sanitize-timing", input: timing, output: sanitizeTiming(timing) });
  out("render", cases);
}

// ---- 8. 指紋鏈 ----
{
  const cases = [];
  for (const b of bases) {
    if (!b.meta) {
      // 沒有 meta.json 的題組（例如 fixtures）：用 Node 版的登記流程合成一份，時間固定
      const now = new Date("2026-01-02T03:04:05.678Z");
      const set = { skeleton: b.skeleton, plan: b.plan, script: b.script, paper: b.paper, check: b.check };
      const m = newMeta({ dir: "x-0001", skeleton: b.skeleton, now });
      stamp(m, set, "skeleton", {}, now); stamp(m, set, "paper", {}, now);
      stamp(m, set, "plan", { model: "m", mode: "manual" }, now); stamp(m, set, "script", { model: "m", mode: "manual" }, now);
      stamp(m, set, "validate", { ok: true, block: 0, warn: 1 }, now);
      if (b.check) stamp(m, set, "blind", { model: "m", mode: "manual", warnings: 0 }, now);
      stamp(m, set, "review", { by: "me" }, now);
      b.meta = m;
    }
    const topic = topicOf(b);
    const set = { skeleton: b.skeleton, plan: b.plan, script: b.script, paper: b.paper, check: b.check };
    const variants = {
      as_is: () => {},
      plan_edited: (s) => { s.plan = clone(s.plan); s.plan.answers[0].answer += "x"; },
      script_edited: (s) => { s.script = clone(s.script); s.script.turns[0].text += " edited"; },
      paper_missing: (s) => { s.paper = undefined; },
      check_missing: (s) => { s.check = undefined; },
    };
    for (const [name, fn] of Object.entries(variants)) {
      const s = { ...set }; fn(s);
      const chain = checkChain(clone(b.meta), s, content);
      cases.push({ id: `chain:${b.id}:${name}`, input: { meta: b.meta, set: s }, output: { chain, status: deriveStatus(chain) } });
    }
  }
  out("chain", cases);
}
console.log("golden 已寫入", OUT);
