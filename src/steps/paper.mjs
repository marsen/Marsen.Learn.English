// 步驟：paper（程式）— 組題目卷
// 讀：plan.json、主題庫　寫：paper.json
// 依主題與答案組出考生看的題目卷（表格、空格、分段、句型），不含答案。
import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { StepError } from "../core/errors.mjs";

// 題目卷：機械轉換，不用 AI。沒被抽到的欄位整列拿掉。
// 每列可帶 section（分段標題）；有 template 的列是行內句子（inline: true），句子裡印出的事實原樣保留。
// 整份的 section_styles 指定每段是 list（每列一行，前面有圓點）還是 paragraph（連成一小段文字）。
import { fieldsOf, splitTemplate } from "../core/lib/template.mjs";

export function buildPaper({ topic, plan, skeleton }) {
  // 骨架階段還沒有答案，題目卷的空格只需要題號與欄位，所以 plan 或 skeleton 都能用。
  const items = plan ? plan.answers : skeleton.slots;
  const qidByField = new Map(items.map((a) => [a.field_id, a.question_id]));
  const rows = [];
  for (const row of topic.form.rows) {
    let out;
    if (row.printed !== undefined) out = { label: row.label, parts: [{ text: row.printed }], ...(row.says ? { says: row.says } : {}) };
    else if (qidByField.has(row.field_id)) {
      const missing = fieldsOf(row).filter((f) => !qidByField.has(f));
      if (missing.length) throw new Error(`句型列 ${row.label} 需要的欄位沒被抽到：${missing.join("、")}（它們必須放在同一個 group）`);
      const parts = row.template
        ? splitTemplate(row).map((p) => (p.text !== undefined ? p : { blank: qidByField.get(p.field), field_id: p.field }))
        : [{ blank: qidByField.get(row.field_id), field_id: row.field_id }];
      out = { label: row.label, field_id: row.field_id, parts };
      if (row.template) out.inline = true;
      if (row.says) out.says = row.says;
    } else continue;
    if (row.section) out.section = row.section;
    rows.push(out);
  }
  const paper = { set_id: plan?.set_id ?? skeleton.set_id ?? null, type: "form_table", title: topic.form.title, instruction: topic.form.instruction, rows };
  if (topic.form.section_styles) paper.section_styles = topic.form.section_styles;
  return paper;
}

export default {
  name: "paper",
  kind: "program",
  needs: ["plan.json"],
  produces: ["paper.json"],
  run({ args, content }) {
    const dir = resolve(args[0]);
    const plan = JSON.parse(readFileSync(join(dir, "plan.json"), "utf8"));
    const topic = content.topics.find((t) => t.id === plan.topic);
    if (!topic) throw new StepError(`主題庫沒有 ${plan.topic}`, 2);
    const paper = buildPaper({ topic, plan });
    return { dir, files: { "paper.json": paper }, stamps: [{ stage: "paper" }], stdout: JSON.stringify(paper, null, 2) };
  },
};
