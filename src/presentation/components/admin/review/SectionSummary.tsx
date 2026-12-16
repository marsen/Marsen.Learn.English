"use client";

import type { ReactNode } from "react";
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
  /** 這段的完成鈕：寬螢幕放在小結最下面，小結收起來也看得到 */
  footer?: ReactNode;
};

/**
 * 每段的小結（可折疊；寬螢幕黏在右欄，窄螢幕在考卷上面）：這段 OK／有問題／待處理數、▶ 從 Section n 開頭播、
 * AI 和老師對整段的意見（都不算進段落完成）。工作室（readOnly）只看不改。
 */
export function SectionSummary(p: Props) {
  const t = useTranslations("review");
  const n = p.progress.section;
  return (
    <div
      data-section-panel
      className="-order-1 min-w-0 rounded-xl border border-border bg-surface text-sm xl:sticky xl:col-start-1 xl:row-start-1 xl:ml-16 xl:self-start xl:top-[calc(var(--review-top,15rem)+0.75rem)] xl:z-[5] xl:shadow-md"
    >
      <details
        open
        data-section-summary={n}
        className="px-4 py-3 xl:max-h-[45vh] xl:overflow-y-auto"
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
            addHint={
              <>
                <span className="block">{t("flow.sectionCommentHint")}</span>
                {p.aiNotes.length > 0 && (
                  <span className="block">{t("flow.sectionAiHint")}</span>
                )}
              </>
            }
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
        </div>
      </details>
      {p.footer && (
        <div className="hidden border-t border-border px-4 py-3 xl:block">{p.footer}</div>
      )}
    </div>
  );
}
