"use client";

import { useTranslations } from "next-intl";
import { Button } from "@/presentation/components/ui/Button";
import type { SectionProgress } from "@/presentation/lib/reviewSections";
import { sectionTarget } from "@/domain/examSet/review";
import { NoteList, type NoteListProps } from "./NoteList";

type Props = Pick<
  NoteListProps,
  | "aiNotes"
  | "aiActions"
  | "notes"
  | "editing"
  | "warnUnsaved"
  | "setEditing"
  | "onSaveNote"
  | "onRemoveNote"
  | "onAiEdit"
  | "onAiDelete"
  | "onAiRestore"
  | "currentTime"
  | "turnStarts"
  | "onSeek"
  | "readOnly"
> & {
  progress: SectionProgress;
  /** 可不可以寫整段意見（有題號剛好和段同名時不行，見 sectionOfTarget） */
  canAdd: boolean;
  /** 這段開頭宣讀（sN-intro）的秒數；沒有就不顯示播放 */
  start: number | null;
  onPlayStart: () => void;
};

/**
 * 每段分頁最上面的小結（可折疊）：這段 OK／有問題／待處理數、▶ 從 Section n 開頭播、
 * AI 和老師對整段的意見（都不算進段落完成）。工作室（readOnly）只看不改。
 */
export function SectionSummary(p: Props) {
  const t = useTranslations("review");
  const n = p.progress.section;
  return (
    <details
      open
      data-section-summary={n}
      className="rounded-xl border border-border bg-surface px-4 py-3 text-sm"
    >
      <summary className="cursor-pointer font-semibold">
        {t("flow.summaryTitle", { n })}
        <span className="ml-2 font-normal text-muted-foreground">
          {!p.readOnly &&
            [
              t("summaryOk", { count: p.progress.ok }),
              t("summaryBad", { count: p.progress.bad }),
              t("pending", { count: p.progress.pending }),
            ].join(t("summaryJoin"))}
          {p.aiNotes.length > 0 &&
            ` · ${t("flow.sectionAiCount", { count: p.aiNotes.length })}`}
        </span>
      </summary>
      <div className="mt-2 grid gap-2">
        {p.start !== null && (
          <div>
            <Button size="xs" variant="secondary" onClick={p.onPlayStart}>
              ▶ {t("flow.playSection", { n })}
            </Button>
          </div>
        )}
        <NoteList
          target={sectionTarget(n)}
          section={n}
          aiNotes={p.aiNotes}
          aiActions={p.aiActions}
          notes={p.notes}
          addLabel={p.canAdd ? t("flow.addSectionComment") : null}
          placeholder={t("flow.sectionCommentPlaceholder")}
          emptyText={null}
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
        {!p.readOnly && p.canAdd && p.notes.length === 0 && (
          <p className="text-xs text-muted-foreground">{t("flow.sectionCommentHint")}</p>
        )}
        {!p.readOnly && (
          <p className="text-xs text-muted-foreground">{t("flow.sectionAiHint")}</p>
        )}
      </div>
    </details>
  );
}
