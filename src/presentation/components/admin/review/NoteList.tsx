"use client";

import { useEffect, useRef } from "react";
import { useTranslations } from "next-intl";
import type { AiNote } from "@/application/examSet/reviewView";
import { Button } from "@/presentation/components/ui/Button";
import { InfoTip } from "@/presentation/components/ui/InfoTip";
import { examSetLabel } from "@/presentation/lib/examSetLabels";
import { clock } from "@/presentation/lib/reviewTime";
import { aiSeverity, type Severity } from "@/presentation/lib/reviewNotes";
import { TimeText, type Seek } from "./TimeText";

/** 老師的意見（畫面上的草稿；key 只給 React 用） */
export type DraftNote = { key: string; target: string | null; text: string };

/** 老師對 AI 意見的處理；沒有就是保留 */
export type DraftAiAction = { action: "edited" | "deleted"; text: string };

/** 正在編輯什麼：老師的意見、新增意見、改寫 AI 意見、把 AI 意見標「不用改」（填原因）。
 * 「不用改」存的值沿用 "deleted"（不搬資料），畫面上不叫刪除，AI 原文照樣顯示。 */
export type Editing =
  | { kind: "note"; key: string }
  | { kind: "new"; target: string }
  | { kind: "aiEdit"; ref: string }
  | { kind: "aiDelete"; ref: string };

export type NoteListProps = {
  /** 新增的意見記在哪裡：題號、段（s1…），或 "set"＝整套／錄音 */
  target: string;
  /** 這些意見屬於完整考卷的第幾段（句子編號只寫 t12 時用來對到那一段） */
  section: number | null;
  aiNotes: AiNote[];
  aiActions: ReadonlyMap<string, DraftAiAction>;
  notes: DraftNote[];
  /** 新增鈕的字；null＝不能新增 */
  addLabel: string | null;
  /** 新增鈕旁邊 ⓘ 的說明；沒有就不顯示 ⓘ */
  addHint?: React.ReactNode;
  /** 寫老師意見的輸入框提示 */
  placeholder: string;
  /** 一則意見都沒有時顯示的字；null＝不顯示 */
  emptyText: string | null;
  /** 沒處理的 AI 意見要不要標「還沒回應」 */
  flagUnhandled?: boolean;
  editing: Editing | null;
  /** 打開的意見框有沒存的字，老師又想做別的事：在框下面提醒 */
  warnUnsaved: boolean;
  setEditing: (e: Editing | null) => void;
  /** key 是 null＝新增 */
  onSaveNote: (key: string | null, target: string, text: string) => void;
  onRemoveNote: (key: string) => void;
  /** text 是 null＝改回 AI 原文 */
  onAiEdit: (ref: string, text: string | null) => void;
  onAiDelete: (ref: string, reason: string) => void;
  onAiRestore: (ref: string) => void;
  currentTime: () => number;
  turnStarts: ReadonlyMap<string, number>;
  onSeek: Seek;
  /** 只看不審（工作室）：沒有新增、修改的按鈕 */
  readOnly?: boolean;
};

const BAR: Record<Severity, string> = {
  info: "border-muted-foreground/40",
  warn: "border-primary",
  block: "border-destructive",
};

/** AI 的意見（可改寫、標「不用改」、還原）和老師的意見（可新增、修改、刪除） */
export function NoteList(p: NoteListProps) {
  const t = useTranslations();
  const r = (key: string, values?: Record<string, string | number>) =>
    t(`review.${key}`, values);
  const isNew = p.editing?.kind === "new" && p.editing.target === p.target;
  const time = (text: string) => (
    <TimeText
      text={text}
      turnStarts={p.turnStarts}
      section={p.section}
      onSeek={p.onSeek}
    />
  );

  return (
    <>
      {p.aiNotes.map((n) => {
        const a = p.aiActions.get(n.ref);
        const deleted = a?.action === "deleted";
        const edited = a?.action === "edited";
        const severity = aiSeverity(n);
        if (p.editing?.kind === "aiEdit" && p.editing.ref === n.ref)
          return (
            <Editor
              warn={p.warnUnsaved}
              key={n.ref}
              initial={edited ? a.text : n.message}
              placeholder={r("commentPlaceholder")}
              withTime
              currentTime={p.currentTime}
              onCancel={() => p.setEditing(null)}
              onSave={(text) => {
                p.onAiEdit(n.ref, text === n.message ? null : text);
                p.setEditing(null);
              }}
            />
          );
        return (
          <div
            key={n.ref}
            className={`grid gap-1 rounded-lg border-l-3 px-3 py-2 ${BAR[severity]} ${deleted ? "bg-muted" : "bg-card"}`}
          >
            <div className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
              <span className="font-bold text-primary-hover">
                {r("aiSeverity", { severity: examSetLabel(t, "severity", severity) })}
              </span>
              {edited && (
                <span className="rounded bg-muted px-1.5">{r("editedTag")}</span>
              )}
              {deleted && (
                <span className="rounded bg-surface px-1.5">{r("handledTag")}</span>
              )}
              {p.flagUnhandled && !a && (
                <span className="rounded bg-surface px-1.5 font-semibold text-destructive">
                  {r("flow.notHandledTag")}
                </span>
              )}
            </div>
            <p>{time(edited ? a.text : n.message)}</p>
            {n.suggestion && !edited && (
              <p className="text-xs text-muted-foreground">
                {r("suggestion", { text: "" })}
                {time(n.suggestion)}
              </p>
            )}
            {edited && (
              <details className="text-xs text-muted-foreground">
                <summary className="cursor-pointer text-primary-hover">
                  {r("showAiOriginal")}
                </summary>
                {time(n.message)}
                {n.suggestion && (
                  <>
                    {" "}
                    {r("suggestion", { text: "" })}
                    {time(n.suggestion)}
                  </>
                )}
              </details>
            )}
            {deleted && a.text && (
              <p className="border-t border-dashed border-border pt-1 text-xs">
                {r("handledReason", { text: a.text })}
              </p>
            )}
            {p.readOnly ? null : p.editing?.kind === "aiDelete" &&
              p.editing.ref === n.ref ? (
              <Editor
                warn={p.warnUnsaved}
                initial=""
                placeholder={r("deleteReasonPlaceholder")}
                saveLabel={r("markHandled")}
                allowEmpty
                currentTime={p.currentTime}
                onCancel={() => p.setEditing(null)}
                onSave={(text) => {
                  p.onAiDelete(n.ref, text);
                  p.setEditing(null);
                }}
              />
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {deleted ? (
                  <Button
                    variant="secondary"
                    size="xs"
                    onClick={() => p.onAiRestore(n.ref)}
                  >
                    {r("restore")}
                  </Button>
                ) : (
                  <>
                    <Button
                      variant="secondary"
                      size="xs"
                      onClick={() => p.setEditing({ kind: "aiEdit", ref: n.ref })}
                    >
                      {r("edit")}
                    </Button>
                    {edited && (
                      <Button
                        variant="secondary"
                        size="xs"
                        onClick={() => p.onAiEdit(n.ref, null)}
                      >
                        {r("revertToAi")}
                      </Button>
                    )}
                    <Button
                      variant="secondary"
                      size="xs"
                      onClick={() => p.setEditing({ kind: "aiDelete", ref: n.ref })}
                    >
                      {r("markHandled")}
                    </Button>
                  </>
                )}
              </div>
            )}
          </div>
        );
      })}

      {p.notes.map((n) =>
        p.editing?.kind === "note" && p.editing.key === n.key ? (
          <Editor
            warn={p.warnUnsaved}
            key={n.key}
            initial={n.text}
            placeholder={p.placeholder}
            withTime
            currentTime={p.currentTime}
            onCancel={() => p.setEditing(null)}
            onSave={(text) => p.onSaveNote(n.key, p.target, text)}
          />
        ) : (
          <div
            key={n.key}
            className="grid gap-1 rounded-lg border-l-3 border-accent bg-accent-soft px-3 py-2"
          >
            <span className="text-xs font-bold text-accent">{r("byTeacher")}</span>
            <p className="whitespace-pre-wrap">{time(n.text)}</p>
            {!p.readOnly && (
              <div className="flex flex-wrap gap-1.5">
                <Button
                  variant="secondary"
                  size="xs"
                  onClick={() => p.setEditing({ kind: "note", key: n.key })}
                >
                  {r("edit")}
                </Button>
                <Button
                  variant="dangerSecondary"
                  size="xs"
                  onClick={() => p.onRemoveNote(n.key)}
                >
                  {r("delete")}
                </Button>
              </div>
            )}
          </div>
        ),
      )}

      {p.aiNotes.length === 0 && p.notes.length === 0 && !isNew && p.emptyText && (
        <p className="text-xs text-muted-foreground">{p.emptyText}</p>
      )}

      {p.readOnly ? null : isNew ? (
        <Editor
          warn={p.warnUnsaved}
          initial=""
          placeholder={p.placeholder}
          withTime
          currentTime={p.currentTime}
          onCancel={() => p.setEditing(null)}
          onSave={(text) => p.onSaveNote(null, p.target, text)}
        />
      ) : p.addLabel === null ? null : (
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => p.setEditing({ kind: "new", target: p.target })}
            className="text-sm text-primary underline"
          >
            {p.addLabel}
          </button>
          {p.addHint && <InfoTip label={t("common.moreInfo")}>{p.addHint}</InfoTip>}
        </div>
      )}
    </>
  );
}

/** 寫意見的小框：可以插入錄音目前的時間 */
function Editor({
  initial,
  placeholder,
  onSave,
  onCancel,
  currentTime,
  withTime = false,
  saveLabel,
  allowEmpty = false,
  warn = false,
}: {
  initial: string;
  placeholder: string;
  onSave: (text: string) => void;
  onCancel: () => void;
  currentTime: () => number;
  withTime?: boolean;
  saveLabel?: string;
  allowEmpty?: boolean;
  warn?: boolean;
}) {
  const t = useTranslations("review");
  const ref = useRef<HTMLTextAreaElement>(null);
  // 小結有自己的捲動框，autoFocus 只捲到輸入框：打開時連下面的按鈕一起捲進來
  const boxRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (boxRef.current?.closest("[data-section-summary]"))
      boxRef.current.scrollIntoView({ block: "nearest" });
  }, []);
  const insertTime = () => {
    const el = ref.current;
    if (!el) return;
    const mark = `${clock(currentTime())} `;
    const at = el.selectionStart ?? el.value.length;
    el.value = el.value.slice(0, at) + mark + el.value.slice(at);
    el.focus();
    el.selectionStart = el.selectionEnd = at + mark.length;
  };
  const save = () => {
    const text = (ref.current?.value ?? "").trim();
    if (text || allowEmpty) onSave(text);
    else onCancel();
  };
  return (
    <div ref={boxRef} data-editing className="grid gap-1.5">
      <textarea
        ref={ref}
        rows={3}
        autoFocus
        defaultValue={initial}
        placeholder={placeholder}
        className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm"
      />
      {warn && (
        <p role="alert" className="text-xs text-destructive">
          {t("unsavedComment")}
        </p>
      )}
      <div className="flex flex-wrap gap-1.5">
        {withTime && (
          <Button variant="secondary" size="xs" onClick={insertTime}>
            {t("insertTime")}
          </Button>
        )}
        <Button variant="primary" size="xs" onClick={save}>
          {saveLabel ?? t("ok")}
        </Button>
        <Button variant="secondary" size="xs" onClick={onCancel}>
          {t("cancel")}
        </Button>
      </div>
    </div>
  );
}
