// 步驟：script（AI）— 寫對話逐字稿
// 讀：plan.json　寫：script.json
// 以答案清單為唯一依據寫對話，並為每個答案標出證據（evidence）。給 AI 的 prompt 樣板在同資料夾的 prompt.md。
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { AssembleError } from "../../core/errors.mjs";
import { fill, labelOf, readPrompt, speakersText } from "../../core/prompt-kit.mjs";
import { showTemplate } from "../../core/lib/template.mjs";

const here = dirname(fileURLToPath(import.meta.url));

// 每種陷阱在「寫逐字稿」階段的要求（已在 script.md 完整說明，這裡只放簡短提醒）
const SCRIPT_TRAP = {
  spelling: "spell it letter by letter, e.g. H-A-R-L-O-W",
  similar_numbers: "mention the confusable twin number within two turns",
  self_correction: "say the wrong_value first, then correct to the answer",
  distractor: "mention the wrong_value nearby, clearly rejected",
  paraphrase: "do not use the form label's words",
  none: "state it directly once",
};

export function buildScriptPrompt({ topic, plan, profile }) {
  const variant = topic.variants.find((v) => v.id === plan.variant);
  const [lo, hi] = profile.target_words.value;
  const answers = [
    "| question_id | form label | answer | accepted | wrong_value | trap | what to do |",
    "|---|---|---|---|---|---|---|",
    ...plan.answers.map((a) => `| ${a.question_id} | ${labelOf(topic, a.field_id)} | ${a.answer} | ${(a.accepted ?? []).join(" / ") || "-"} | ${a.wrong_value ?? "-"} | ${a.trap} | ${SCRIPT_TRAP[a.trap]} |`),
  ].join("\n");
  const qidOf = (f) => plan.answers.find((a) => a.field_id === f)?.question_id;
  const rows = topic.form.rows
    .filter((r) => r.printed !== undefined || plan.answers.some((a) => a.field_id === r.field_id))
    .map((r) => {
      if (r.printed !== undefined) return `  - ${r.label}: ${r.printed}`;
      const section = r.section ? `[${r.section}] ` : "";
      if (!r.template) return `  - ${section}${r.label}: (question ${qidOf(r.field_id)})`;
      const must = r.says?.length ? `   <- the conversation MUST say: ${r.says.join(", ")}` : "";
      return `  - ${section}${showTemplate(r, (f) => `(question ${qidOf(f)})`)}${must}`;
    }).join("\n");
  return fill(readPrompt(here), {
    TOPIC_TITLE: `${topic.title} (${topic.id})`,
    VARIANT_SETTING: variant.setting,
    SETTING: plan.scenario?.setting ?? "",
    ACCENT: plan.scenario?.accent ?? "en-GB",
    SPEAKERS: speakersText(topic),
    FORM_TITLE: topic.form.title,
    FORM_ROWS: rows,
    ANSWERS: answers,
    TARGET_WORDS: `${lo} to ${hi}`,
    WARMUP: String(profile.min_warmup_turns.value),
    MIN_GAP: String(profile.min_gap_words.value),
  });
}


export function assembleScript({ script, setId }) {
  if (!Array.isArray(script.turns) || !Array.isArray(script.evidence)) throw new AssembleError("script 需要 turns 與 evidence 兩個陣列");
  return { set_id: setId, turns: script.turns, evidence: script.evidence };
}

export default {
  name: "script",
  kind: "ai",
  needs: ["plan.json"],
  produces: "script.json",
  stage: "script",
  retries: true,
  prompt: ({ load, topic, profile }) => buildScriptPrompt({ topic, plan: load("plan.json"), profile }),
  assemble: ({ input, setId }) => assembleScript({ script: input, setId }),
};
