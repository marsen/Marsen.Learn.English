// 三個 AI 步驟（plan、script、blind）共用的 prompt 零件：填樣板、把欄位轉成學生看到的那行字。
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fieldsOf, showTemplate } from "./lib/template.mjs";

// 讀某個步驟資料夾裡的 prompt.md（stepDir 是該步驟資料夾的路徑）
export const readPrompt = (stepDir) => readFileSync(join(stepDir, "prompt.md"), "utf8");

export const fill = (tpl, vars) => tpl.replace(/\{\{(\w+)\}\}/g, (_, k) => {
  if (!(k in vars)) throw new Error(`prompt 範本有未填的變數：${k}`);
  return vars[k];
});

// 學生在答題卷上看到的那一行字：句型列顯示整句（這題的空格是 ____，同句的別題空格是 (another blank)），一般列顯示標籤。
export const rowOfField = (topic, fieldId) => topic.form.rows.find((r) => fieldsOf(r).includes(fieldId));
export const labelOf = (topic, fieldId) => {
  const r = rowOfField(topic, fieldId);
  if (!r) return fieldId;
  return r.template ? showTemplate(r, (f) => (f === fieldId ? "____" : "(another blank)")) : r.label;
};
export const speakersText = (topic) => topic.speakers.map((s) => `  - ${s.id}: ${s.role}`).join("\n");
export const printedText = (topic) => topic.form.rows.filter((r) => r.printed !== undefined).map((r) => `  - ${r.label}: ${r.printed}`).join("\n") || "  (none)";

