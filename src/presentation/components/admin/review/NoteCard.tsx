"use client";

import { useTranslations } from "next-intl";
import type { AiNote, ReviewQuestion } from "@/application/examSet/reviewView";
import { Button } from "@/presentation/components/ui/Button";
import { examSetLabel } from "@/presentation/lib/examSetLabels";
import { clock } from "@/presentation/lib/reviewTime";
import { aiSeverity, chipSummary, type Severity } from "@/presentation/lib/reviewNotes";
import { NoteList, type DraftAiAction, type DraftNote, type Editing } from "./NoteList";
import { TimeButton, type Seek } from "./TimeText";

type Props = {
  /** 題號，或 "set"＝整套／錄音 */
  target: string;
  question: ReviewQuestion | null;
  aiNotes: AiNote[];
  aiActions: ReadonlyMap<string, DraftAiAction>;
  notes: DraftNote[];
  active: boolean;
  /** 判定：true＝OK，false＝有問題，undefined＝還沒判 */
  verdict: boolean | undefined;
  /** 判 OK 但還沒判完的原因 */
  unfinished?: Unfinished;
  onVerdict: (ok: boolean) => void;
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
  /** 點小標籤：展開這一張 */
  onSelect: () => void;
  /** 按 ✕：收起來 */
  onCollapse: () => void;
  currentTime: () => number;
  turnStarts: ReadonlyMap<string, number>;
  onSeek: Seek;
  /** 一段一段審（完整考卷）：判 OK 時，沒處理的 AI 意見要標「還沒處理」並提醒；預設 OK 要再按一次確認 */
  flow?: { openAi: number; needsConfirm: boolean };
  /** 只看不審（工作室，#291）：沒有判定、意見的按鈕，也不顯示判定記號 */
  readOnly?: boolean;
};

/** 嚴重程度的顏色：提醒灰、注意橘、嚴重紅（小標籤的圓點、意見左邊的色條） */
const DOT: Record<Severity, string> = {
  info: "bg-muted-foreground/40",
  warn: "bg-primary",
  block: "bg-destructive",
};
/** 判 OK 但還沒判完的原因：AI 意見沒處理、預設 OK 沒確認 */
export type Unfinished = "ai" | "confirm";

/**
 * 判定的記號：灰 ● 還沒判、綠 ✓ OK、紅 ✗ 有問題；
 * 判 OK 但還沒判完：AI 意見沒處理標橘 ⚠、預設 OK 沒確認標灰 ✓（確認後變綠）
 */
export function VerdictMark({
  verdict,
  unfinished,
}: {
  verdict: boolean | undefined;
  unfinished?: Unfinished;
}) {
  const t = useTranslations("review");
  const [mark, cls, label] =
    verdict === true && unfinished === "ai"
      ? ["⚠\uFE0E", "text-primary-hover", t("okUnfinished")]
      : verdict === true && unfinished === "confirm"
        ? ["✓", "text-muted-foreground", t("flow.missingConfirm")]
        : verdict === true
          ? ["✓", "text-accent", t("ok")]
          : verdict === false
            ? ["✗", "text-destructive", t("needsFixing")]
            : ["●", "text-muted-foreground", t("notChecked")];
  return (
    <span
      role="img"
      aria-label={label}
      title={label}
      className={`text-sm font-bold ${cls}`}
    >
      {mark}
    </span>
  );
}

/**
 * 考卷上的判定記號。預設 OK 沒確認（灰 ✓）時是按鈕：老師看著答案點一下就確認，變綠 ✓。
 * 放在選題按鈕外面（按鈕不能包按鈕）。
 */
export function PaperMark({
  verdict,
  unfinished,
  onConfirm,
}: {
  verdict: boolean | undefined;
  unfinished?: Unfinished;
  onConfirm?: () => void;
}) {
  const t = useTranslations("review");
  if (verdict === true && unfinished === "confirm" && onConfirm)
    return (
      <button
        type="button"
        onClick={onConfirm}
        title={t("confirmOk")}
        aria-label={t("confirmOk")}
        className="rounded px-0.5 hover:bg-accent-soft"
      >
        <VerdictMark verdict={verdict} unfinished={unfinished} />
      </button>
    );
  return <VerdictMark verdict={verdict} unfinished={unfinished} />;
}

/**
 * 批註卡：一題（或整套）的 AI 意見與老師的意見。
 * 沒在看的時候縮成一個小標籤（幾則 AI、幾則老師，圓點顏色＝最嚴重的 AI 意見），點了才展開。
 */
export function NoteCard(p: Props) {
  const t = useTranslations();
  const r = (key: string, values?: Record<string, string | number>) =>
    t(`review.${key}`, values);
  const label = (kind: Parameters<typeof examSetLabel>[1], v: string | null) =>
    examSetLabel(t, kind, v);
  const q = p.question;
  const name = q ? r("questionN", { n: q.number }) : r("wholeSet");
  const severityOf = (n: AiNote) => aiSeverity(n);
  const isDeleted = (n: AiNote) => p.aiActions.get(n.ref)?.action === "deleted";

  if (!p.active) {
    const sum = chipSummary(
      p.aiNotes.map((n) => ({ severity: severityOf(n), deleted: isDeleted(n) })),
      p.notes.length,
    );
    const parts = [
      sum.ai > 0 && r("chipAi", { count: sum.ai }),
      sum.teacher > 0 && r("chipTeacher", { count: sum.teacher }),
      sum.deleted > 0 && r("chipHandled", { count: sum.deleted }),
    ].filter(Boolean);
    // 滑鼠移上去先瞄第一則
    const firstAi = p.aiNotes.find((n) => !isDeleted(n));
    const firstText = firstAi
      ? (p.aiActions.get(firstAi.ref)?.text ?? firstAi.message)
      : p.notes[0]?.text;
    // 題目卡縮成「判定符號 Q3」；滑鼠移上去看第一則意見
    if (q)
      return (
        <button
          type="button"
          onClick={p.onSelect}
          title={firstText ? firstText.slice(0, 80) : name}
          className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2 py-0.5 text-xs whitespace-nowrap text-muted-foreground hover:border-primary"
        >
          {!p.readOnly && <VerdictMark verdict={p.verdict} unfinished={p.unfinished} />}
          {r("questionShort", { n: q.number })}
        </button>
      );
    return (
      <button
        type="button"
        onClick={p.onSelect}
        title={firstText ? firstText.slice(0, 80) : undefined}
        className="inline-flex items-center gap-2 rounded-full border border-border bg-surface px-3 py-0.5 text-[0.8125rem] whitespace-nowrap text-muted-foreground hover:border-primary"
      >
        {!p.readOnly && <VerdictMark verdict={p.verdict} unfinished={p.unfinished} />}
        <b className="text-heading">{name}</b>
        {sum.worst && (
          <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[sum.worst]}`} />
        )}
        <span>{parts.length > 0 ? parts.join(" · ") : r("noComments")}</span>
      </button>
    );
  }

  return (
    <div className="grid gap-2 rounded-xl border border-primary bg-surface p-3 text-sm leading-relaxed ring-3 ring-primary-soft">
      <div className="flex items-center gap-2">
        <b className="text-heading">{name}</b>
        {!q && (
          <span title={r("wholeSetHint")} className="cursor-help text-muted-foreground">
            ⓘ
          </span>
        )}
        <button
          type="button"
          onClick={p.onCollapse}
          aria-label={r("close")}
          title={r("close")}
          className="ml-auto grid h-7 w-7 place-items-center rounded-full text-xs text-muted-foreground ring-1 ring-border ring-inset hover:bg-muted"
        >
          ✕
        </button>
      </div>
      {!p.readOnly && (
        <div
          role="group"
          aria-label={r("verdictGroup")}
          className="flex flex-wrap items-center gap-1.5"
        >
          <Button
            size="xs"
            variant={p.verdict === true ? "success" : "secondary"}
            aria-pressed={p.verdict === true}
            onClick={() => p.onVerdict(true)}
          >
            ✓ {r("ok")}
          </Button>
          <Button
            size="xs"
            variant={p.verdict === false ? "danger" : "secondary"}
            aria-pressed={p.verdict === false}
            onClick={() => p.onVerdict(false)}
          >
            ✗ {r("needsFixing")}
          </Button>
          {p.verdict === undefined && (
            <span className="text-xs text-muted-foreground">{r("notChecked")}</span>
          )}
          {p.flow?.needsConfirm && p.verdict === true && (
            <span className="text-xs font-semibold text-primary-hover" data-needs-confirm>
              {r("flow.confirmDefault")}
            </span>
          )}
          {p.flow && p.verdict === true && p.flow.openAi > 0 && (
            <span className="text-xs font-semibold text-destructive" data-open-ai>
              {r("flow.openAiHint", { count: p.flow.openAi })}
            </span>
          )}
        </div>
      )}
      {q && (
        <>
          <details className="text-xs">
            <summary className="cursor-pointer text-muted-foreground">
              {r("answerDetails")}
            </summary>
            <dl className="mt-1 grid grid-cols-[6.5rem_1fr] gap-x-2 gap-y-0.5">
              {q.ieltsSection !== null && (
                <>
                  <dt className="text-muted-foreground">{r("full.section")}</dt>
                  <dd>{r("full.sectionN", { n: q.ieltsSection })}</dd>
                </>
              )}
              {q.options && (
                <>
                  <dt className="text-muted-foreground">{r("full.options")}</dt>
                  <dd>
                    {q.options.map((o) => (
                      <div
                        key={o.key}
                        className={o.key === q.answer ? "font-semibold" : undefined}
                      >
                        {o.key}. {o.text}
                        {o.key === q.answer && " ✓"}
                      </div>
                    ))}
                  </dd>
                </>
              )}
              <dt className="text-muted-foreground">{r("accepted")}</dt>
              <dd>
                {q.accepted.length > 0
                  ? q.accepted.join(t("common.listSeparator"))
                  : t("common.none")}
              </dd>
              <dt className="text-muted-foreground">{r("trap")}</dt>
              <dd>
                {label("trap", q.trap)}
                {q.wrongValue && ` ${r("wrongValue", { value: q.wrongValue })}`}
              </dd>
              <dt className="text-muted-foreground">{r("answerPolicy")}</dt>
              <dd>{label("answerPolicy", q.answerPolicy)}</dd>
              <dt className="text-muted-foreground">{r("answerType")}</dt>
              <dd>{label("answerType", q.answerType)}</dd>
              {q.note && (
                <>
                  <dt className="text-muted-foreground">{r("note")}</dt>
                  <dd>{q.note}</dd>
                </>
              )}
              {q.evidence && (
                <>
                  <dt className="text-muted-foreground">{r("evidence")}</dt>
                  <dd>
                    {q.evidence.start !== null && (
                      <TimeButton
                        seconds={q.evidence.start}
                        turn={q.evidence.turn}
                        onSeek={p.onSeek}
                      >
                        {q.evidence.turn} {clock(q.evidence.start)}
                      </TimeButton>
                    )}{" "}
                    {q.evidence.quote}
                  </dd>
                </>
              )}
            </dl>
          </details>
        </>
      )}

      <NoteList
        target={p.target}
        section={q?.ieltsSection ?? null}
        aiNotes={p.aiNotes}
        aiActions={p.aiActions}
        notes={p.notes}
        addLabel={r("addComment")}
        placeholder={r("commentPlaceholder")}
        emptyText={r("noComments")}
        flagUnhandled={p.flow !== undefined && p.verdict === true}
        editing={p.editing}
        warnUnsaved={p.warnUnsaved}
        setEditing={p.setEditing}
        onSaveNote={p.onSaveNote}
        onRemoveNote={p.onRemoveNote}
        onAiEdit={p.onAiEdit}
        onAiDelete={p.onAiDelete}
        onAiRestore={p.onAiRestore}
        currentTime={p.currentTime}
        turnStarts={p.turnStarts}
        onSeek={p.onSeek}
        readOnly={p.readOnly}
      />
    </div>
  );
}
