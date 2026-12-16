import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../../messages/zh-TW.json";
import type { AiNote } from "@/application/examSet/reviewView";
import { SectionSummary } from "./SectionSummary";

const aiNote: AiNote = {
  ref: "finding:0",
  kind: "finding",
  questionId: null,
  message: "AI 說這段太像模板",
  suggestion: null,
  warningId: null,
  rule: null,
  aiRuling: null,
  category: "naturalness",
  severity: "warn",
  ieltsSection: 2,
};

const render = (props: Partial<Parameters<typeof SectionSummary>[0]> = {}) =>
  renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
      <SectionSummary
        progress={{ section: 2, ok: 0, bad: 0, pending: 10, status: "notStarted" }}
        aiNotes={[aiNote]}
        aiActions={new Map()}
        notes={[]}
        canAdd
        editing={null}
        warnUnsaved={false}
        setEditing={() => {}}
        onSaveNote={() => {}}
        onRemoveNote={() => {}}
        onAiEdit={() => {}}
        onAiDelete={() => {}}
        onAiRestore={() => {}}
        start={null}
        onPlayStart={() => {}}
        currentTime={() => 0}
        turnStarts={new Map()}
        onSeek={() => {}}
        {...props}
      />
    </NextIntlClientProvider>,
  );

const r = messages.review;
const button = (label: string) => new RegExp(`<button[^>]*>${label.replace("+", "\\+")}`);

describe("SectionSummary 整段意見", () => {
  it("還沒寫過：有新增鈕和 ⓘ 說明，AI 意見可以修改", () => {
    const html = render();
    expect(html).toMatch(button(r.flow.addSectionComment));
    expect(html).toContain(r.flow.sectionCommentHint);
    expect(html).toContain(r.flow.sectionAiHint);
    expect(html).toMatch(button(r.edit));
    expect(html).toMatch(button(r.markHandled));
  });

  it("新增時打開輸入框，可以插入錄音時間；別段的新增不會開在這裡", () => {
    const html = render({ editing: { kind: "new", target: "s2" } });
    expect(html).toContain(r.flow.sectionCommentPlaceholder);
    expect(html).toContain(r.insertTime);
    expect(render({ editing: { kind: "new", target: "s1" } })).not.toContain("<textarea");
  });

  it("寫過的意見可以修改、刪除；沒有 AI 意見就不說明 AI 意見", () => {
    const html = render({
      aiNotes: [],
      notes: [{ key: "n1", target: "s2", text: "用詞太美式" }],
    });
    expect(html).toContain("用詞太美式");
    expect(html).toMatch(button(r.edit));
    expect(html).toMatch(button(r.delete));
    expect(html).not.toContain(r.flow.sectionAiHint);
  });

  it("處理整段 AI 意見時有原因框", () => {
    const html = render({ editing: { kind: "aiDelete", ref: "finding:0" } });
    expect(html).toContain(r.deleteReasonPlaceholder);
  });

  it("存過的原因看得到，可以復原", () => {
    const html = render({
      aiActions: new Map([["finding:0", { action: "deleted", text: "這個太嚴了" }]]),
    });
    expect(html).toContain("這個太嚴了");
    expect(html).toMatch(button(r.restore));
  });

  it("工作室（readOnly）只看得到意見，沒有任何按鈕", () => {
    const html = render({
      readOnly: true,
      notes: [{ key: "n1", target: "s2", text: "用詞太美式" }],
    });
    expect(html).toContain(aiNote.message);
    expect(html).toContain("用詞太美式");
    expect(html).not.toContain("<button");
  });
});
