// 步驟：plan（AI）— 填值
// 讀：skeleton.json　寫：plan.json
// AI 只填「值」（答案、可接受寫法、wrong_value）。欄位、陷阱、比對規則、題號一律由骨架決定，
// 這裡把兩邊合起來。給 AI 的 prompt 樣板在同資料夾的 prompt.md。
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { AssembleError } from "../../core/errors.mjs";
import { fill, labelOf, readPrompt, speakersText, printedText } from "../../core/prompt-kit.mjs";

const here = dirname(fileURLToPath(import.meta.url));

// 每種陷阱在「填值」階段的要求
const PLAN_TRAP = {
  spelling: "SPELLING: a name that will be spelled out letter by letter. Choose a plausible, uncommon-but-real-sounding word of 5 to 10 letters, with a letter pattern that is easy to mishear (double letters, silent letters). Not a famous name.",
  similar_numbers: "SIMILAR NUMBERS: the answer must contain a confusable chunk: a teen next to its 'ty' twin, i.e. 13 vs 30, 14 vs 40 ... 19 vs 90 (for example 15, or 3417 which contains 17/70). Pick a value that contains such a chunk.",
  self_correction: "SELF-CORRECTION: also give `wrong_value`, the first (wrong) value the speaker will say before correcting to the answer. Same type and format as the answer, but different.",
  distractor: "DISTRACTOR: also give `wrong_value`, another plausible value of the same kind that will be mentioned near the answer but is NOT the answer.",
  paraphrase: "PARAPHRASE: nothing extra to give here; in the talk this will be said in different words from the form label.",
  none: "PLAIN: a clear, plausible value; no extra requirement.",
};
export function buildPlanPrompt({ topic, skeleton, profile }) {
  const variant = topic.variants.find((v) => v.id === skeleton.variant);
  const slots = [
    "| question_id | form label | type | answer_policy | max words | trap requirement |",
    "|---|---|---|---|---|---|",
    ...skeleton.slots.map((s) => `| ${s.question_id} | ${labelOf(topic, s.field_id)}${s.group ? ` (group: ${s.group})` : ""} | ${s.type} | ${s.answer_policy} | ${s.max_words} | ${PLAN_TRAP[s.trap]} |`),
  ].join("\n");
  return fill(readPrompt(here), {
    TOPIC_TITLE: `${topic.title} (${topic.id})`,
    VARIANT_SETTING: variant.setting,
    SPEAKERS: speakersText(topic),
    FORM_TITLE: topic.form.title,
    FORM_INSTRUCTION: topic.form.instruction,
    PRINTED_ROWS: printedText(topic),
    SLOTS: slots,
    PHONE_PREFIX: profile.fiction.phone_prefix.replace(/^(\d{5})(\d{3})$/, "$1 $2"),
    EMAIL_DOMAIN: profile.fiction.email_domain,
    BLACKLIST: profile.fiction.name_blacklist.join(", "),
  });
}


export function assemblePlan({ skeleton, values, setId }) {
  const given = new Map();
  for (const v of values.values ?? []) {
    if (given.has(v.question_id)) throw new AssembleError(`values 裡 ${v.question_id} 重複`);
    given.set(v.question_id, v);
  }
  const known = new Set(skeleton.slots.map((s) => s.question_id));
  for (const id of given.keys()) if (!known.has(id)) throw new AssembleError(`values 有骨架沒有的題號：${id}`);
  const answers = skeleton.slots.map((s) => {
    const v = given.get(s.question_id);
    if (!v) throw new AssembleError(`values 缺少 ${s.question_id}`);
    if (typeof v.answer !== "string" || !v.answer.trim()) throw new AssembleError(`${s.question_id} 沒有 answer`);
    return {
      question_id: s.question_id, field_id: s.field_id, answer: v.answer.trim(), accepted: v.accepted ?? [],
      type: s.type, trap: s.trap, answer_policy: s.answer_policy,
      ...(v.wrong_value ? { wrong_value: v.wrong_value } : {}),
      ...(v.note ? { note: v.note } : {}),
    };
  });
  return {
    set_id: setId, topic: skeleton.topic, variant: skeleton.variant, recipe: skeleton.recipe, seed: skeleton.seed,
    scenario: values.scenario ?? {}, answers,
  };
}


export default {
  name: "plan",
  kind: "ai",
  needs: ["skeleton.json"],
  produces: "plan.json",
  stage: "plan",          // 登記到 meta.json 的階段名
  retries: true,          // 驗證沒過時可重寫，有次數上限
  prompt: ({ load, topic, profile }) => buildPlanPrompt({ topic, skeleton: load("skeleton.json"), profile }),
  assemble: ({ load, input, setId }) => assemblePlan({ skeleton: load("skeleton.json"), values: input, setId }),
};
