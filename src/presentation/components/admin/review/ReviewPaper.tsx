"use client";

import { Fragment } from "react";
import { useTranslations } from "next-intl";
import type { PaperView } from "@/application/exam/paperView";
import type { ReviewQuestion } from "@/application/examSet/reviewView";
import { PaperMark, type Unfinished } from "./NoteCard";

type Props = {
  paper: PaperView;
  questions: ReadonlyMap<string, ReviewQuestion>;
  /** 老師正在看的題目（或 "set"＝整套） */
  active: string | null;
  /** 每題的判定：true＝OK，false＝有問題，沒有＝還沒判；null＝只看不審（工作室），不畫判定記號 */
  verdicts: ReadonlyMap<string, boolean> | null;
  /** 錄音正在講答案的題目 */
  listening: string | null;
  /** 判 OK 但還沒判完的題（一段一段審才有） */
  unfinished?: ReadonlyMap<string, Unfinished>;
  /** 點灰 ✓ 確認預設 OK */
  onConfirm?: (questionId: string) => void;
  onSelect: (questionId: string) => void;
  onPlay: (questionId: string) => void;
  /** 標題當作「整套」的批註錨點；完整考卷裡的填空區塊不用（錨點在整份考卷的標題） */
  withSetAnchor?: boolean;
};

function nextIsPunctuation(
  part: PaperView["sections"][number]["rows"][number]["parts"][number] | undefined,
) {
  return part?.kind === "text" && /^[.,;:!?]/.test(part.text);
}

/** 說明文字裡的全大寫片語照雅思格式加粗（跟考試頁一樣） */
function Instruction({ text }: { text: string }) {
  const out: React.ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(/[A-Z][A-Z/]+(?: [A-Z/]+)*/g)) {
    out.push(text.slice(last, m.index));
    out.push(<b key={m.index}>{m[0]}</b>);
    last = (m.index ?? 0) + m[0].length;
  }
  out.push(text.slice(last));
  return <p className="mb-4 italic">{out}</p>;
}

/**
 * 審稿用的考卷：跟學生看到的一樣（ExamPaper），只是空格裡填好標準答案。
 * 點空格＝看這一題的意見；空格前的 ▶＝從答案那句開始聽。
 * data-anchor 給批註欄拉線用。
 */
export function ReviewPaper({
  paper,
  questions,
  active,
  verdicts,
  listening,
  unfinished,
  onConfirm,
  onSelect,
  onPlay,
  withSetAnchor = true,
}: Props) {
  const t = useTranslations("review");
  return (
    <div className="min-w-0 rounded-xl border border-border bg-surface px-5 py-4 leading-loose">
      <h2
        data-anchor={withSetAnchor ? "set" : undefined}
        className="my-3 text-center font-semibold"
      >
        {paper.title}
      </h2>
      {paper.instruction && <Instruction text={paper.instruction} />}
      {paper.sections.map((section, si) => {
        const Group = section.style === "paragraph" ? "p" : "div";
        return (
          <section key={si}>
            {section.title && (
              <h3 className="mt-5 mb-1 font-semibold">{section.title}</h3>
            )}
            <Group>
              {section.rows.map((row, ri) => {
                const Line = section.style === "paragraph" ? "span" : "div";
                return (
                  <Line key={ri} className={section.style === "paragraph" ? "" : "my-2"}>
                    {section.style === "list" && "• "}
                    {!row.inline && row.label && `${row.label}: `}
                    {row.parts.map((part, pi) => {
                      if (part.kind === "text") return <span key={pi}>{part.text} </span>;
                      const q = questions.get(part.questionId);
                      const on = active === part.questionId;
                      const hearing = listening === part.questionId;
                      const verdict = verdicts?.get(part.questionId);
                      // 還沒判：底線用虛線；有問題：紅色粗底線
                      const line =
                        verdict === undefined
                          ? "border-dashed border-foreground"
                          : verdict
                            ? "border-foreground"
                            : "border-b-2 border-destructive";
                      return (
                        <Fragment key={pi}>
                          <span className="whitespace-nowrap">
                            {q?.evidence?.start != null && (
                              <button
                                type="button"
                                onClick={() => onPlay(part.questionId)}
                                aria-label={t("playFrom", { n: part.number })}
                                title={t("playFrom", { n: part.number })}
                                className="mr-0.5 inline-grid h-6 w-6 place-items-center rounded-full text-[0.6rem] text-primary-hover ring-1 ring-border ring-inset hover:bg-primary-soft"
                              >
                                ▶
                              </button>
                            )}
                            <button
                              type="button"
                              data-anchor={part.questionId}
                              onClick={() => onSelect(part.questionId)}
                              aria-pressed={on}
                              className="rounded"
                            >
                              <span
                                className={`mx-1 inline-flex h-6 w-6 items-center justify-center rounded-full bg-primary text-xs font-bold text-primary-foreground ${hearing ? "ring-4 ring-primary-soft" : ""}`}
                              >
                                {part.number}
                              </span>
                              <span
                                className={`inline-block min-w-28 border-b sm:min-w-40 ${line} px-1 text-left leading-normal font-semibold ${on || hearing ? "bg-primary-soft" : "hover:bg-primary-soft"} ${hearing ? "outline-2 outline-primary" : ""}`}
                              >
                                {q?.answer ?? "?"}
                              </span>
                            </button>
                            {verdicts && (
                              <span className="ml-0.5">
                                <PaperMark
                                  verdict={verdict}
                                  unfinished={unfinished?.get(part.questionId)}
                                  onConfirm={
                                    onConfirm && (() => onConfirm(part.questionId))
                                  }
                                />
                              </span>
                            )}
                          </span>
                          {/* 空格放在不換行的範圍外面，太窄時才能換行；下一段是標點就不空 */}
                          {nextIsPunctuation(row.parts[pi + 1]) ? "" : " "}
                        </Fragment>
                      );
                    })}
                    {section.style === "paragraph" && " "}
                  </Line>
                );
              })}
            </Group>
          </section>
        );
      })}
    </div>
  );
}
