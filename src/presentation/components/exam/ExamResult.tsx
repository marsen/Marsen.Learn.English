"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import type { AttemptResultView } from "@/application/exam/examResult";
import {
  resultGroups,
  sectionAnchor,
  showSectionJump,
  visibleItems,
  wrongCount,
} from "@/presentation/lib/resultView";
import { buttonClass, Button } from "@/presentation/components/ui/Button";
import { ResultCard } from "./ResultCard";
import { useClipPlayer } from "./useClipPlayer";

/** 跳到某處時讓出網站頂列（--shell-top）和跳段那條的高度 */
export const BELOW_STICKY = "scroll-mt-[calc(var(--shell-top,0px)+4.5rem)]";

/**
 * 批改結果：分數，再來一題一張卡；完整考卷照 Section 分組。
 * 完整考卷有跳段那條（黏在頂端）；有錯題就能切「只看錯題」（#353，不記在網址）。
 * 有「聽答案那句」（#410）：整頁一個播放器，一次只播一題。
 * guest：看不到正解的人；「只看錯題」時在列表上方提示註冊（連到頁尾的註冊框 #signup）。
 */
export function ExamResult({
  result,
  guest = false,
}: {
  result: AttemptResultView;
  guest?: boolean;
}) {
  const t = useTranslations();
  const [wrongOnly, setWrongOnly] = useState(false);
  const line = useClipPlayer(
    `/exam/result/${encodeURIComponent(result.attemptId)}/audio`,
  );
  const groups = resultGroups(result);
  const wrong = wrongCount(result.results);
  const sectionScore = (s: AttemptResultView["sections"][number]) =>
    t("result.sectionScore", { n: s.section, correct: s.correct, total: s.total });

  const showWrongOnly = () => {
    // 正在播的那張卡會消失就停，不然找不到地方按停止
    const active = result.results.find((r) => r.questionId === line.state?.key);
    if (active?.correct) line.stop();
    setWrongOnly(true);
  };

  return (
    <div className="grid gap-6">
      <div>
        <p className="text-sm text-muted-foreground">{result.title}</p>
        <p className="mt-1 text-3xl font-semibold">
          {result.score} / {result.total}
        </p>
        {result.band !== null && (
          <p className="mt-1 text-lg font-semibold">
            {t("result.band", { band: result.band.toFixed(1) })}
          </p>
        )}
      </div>
      {showSectionJump(result) && (
        <nav
          aria-label={t("result.jumpToSection")}
          className="sticky top-(--shell-top,0px) z-10 -mx-4 bg-background/95 px-4 py-2 backdrop-blur"
        >
          <ul className="grid grid-cols-4 gap-2">
            {result.sections.map((s) => (
              <li key={s.section}>
                <a
                  href={`#${sectionAnchor(s.section)}`}
                  aria-label={sectionScore(s)}
                  className={buttonClass({
                    variant: "secondary",
                    size: "xs",
                    touch: true,
                    className: "w-full",
                  })}
                >
                  {t("result.sectionChip", {
                    n: s.section,
                    correct: s.correct,
                    total: s.total,
                  })}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      )}
      {wrong > 0 && (
        <div
          role="group"
          aria-label={t("result.filter")}
          className="flex flex-wrap items-center gap-2"
        >
          <Button
            size="sm"
            touch
            variant={wrongOnly ? "secondary" : "primary"}
            aria-pressed={!wrongOnly}
            onClick={() => setWrongOnly(false)}
          >
            {t("result.showAll")}
          </Button>
          <Button
            size="sm"
            touch
            variant={wrongOnly ? "primary" : "secondary"}
            aria-pressed={wrongOnly}
            onClick={showWrongOnly}
          >
            {t("result.showWrong", { n: wrong })}
          </Button>
        </div>
      )}
      {guest && wrongOnly && (
        <p className="text-sm">
          <a href="#signup" className="text-primary underline">
            {t("result.signupWrongTitle", { n: wrong })}
          </a>
        </p>
      )}
      {groups.map((g) => {
        const items = visibleItems(g.items, wrongOnly);
        // 沒有標題的組（單段考卷、對不到段的）只看錯題時全對就整組不畫；有標題的段留著，寫「這段全對」
        if (!g.score && items.length === 0) return null;
        return (
          <section
            key={g.key}
            id={g.score ? sectionAnchor(g.score.section) : undefined}
            className={`grid gap-3 ${BELOW_STICKY}`}
          >
            {g.score && (
              <h2 className="flex flex-wrap items-baseline gap-x-2 font-semibold">
                {sectionScore(g.score)}
                <span className="text-sm font-normal text-muted-foreground">
                  {g.wrong > 0
                    ? t("result.sectionWrong", { n: g.wrong })
                    : t("result.sectionAllCorrect")}
                </span>
              </h2>
            )}
            {items.length > 0 && (
              <ol className="grid gap-3">
                {items.map((r) => (
                  <ResultCard
                    key={r.questionId}
                    r={r}
                    audioStatus={
                      line.state?.key === r.questionId ? line.state.status : "idle"
                    }
                    onToggleLine={(clip) => line.toggle(r.questionId, clip)}
                  />
                ))}
              </ol>
            )}
          </section>
        );
      })}
    </div>
  );
}
