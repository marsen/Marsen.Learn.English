"use client";

import type { ReactNode } from "react";
import { useTranslations } from "next-intl";
import { Button } from "@/presentation/components/ui/Button";
import { ExamSteps, type ExamPage } from "./ExamSteps";

/** 完整考卷：換段＋未填題數，中間點開是各段清單 */
type PagingProps = {
  kind: "paging";
  left: { section: number; left: number }[];
  page: ExamPage;
  playing: number | null;
  prevPage: number | null;
  nextPage: ExamPage | null;
  onPage: (page: ExamPage) => void;
};

/** 單段考卷：未填題數＋交卷 */
type SubmitProps = { kind: "submit"; left: number; submitButton: ReactNode };

/**
 * 手機考試的底部列（#332）：固定在畫面底部，只在手機顯示（電腦的翻頁、交卷按鈕在內容下面）。
 * 打字時（填空、下拉選單有焦點）藏起來，不跟鍵盤搶空間：外層要有 group/exam。
 */
export function ExamBottomBar(props: PagingProps | SubmitProps) {
  const t = useTranslations("exam.focus");
  const leftText = (n: number) => (n > 0 ? t("left", { count: n }) : t("allDone"));

  return (
    <div
      role="region"
      aria-label={t("bar")}
      className="fixed inset-x-0 bottom-0 z-20 border-t border-border bg-background/95 px-3 pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] backdrop-blur md:hidden group-has-[:is(input[type=text],select):focus]/exam:hidden"
    >
      {props.kind === "submit" ? (
        <div className="flex items-center justify-between gap-3">
          <span className="text-sm">{leftText(props.left)}</span>
          {props.submitButton}
        </div>
      ) : (
        <PagingBar {...props} leftText={leftText} />
      )}
    </div>
  );
}

function PagingBar({
  left,
  page,
  playing,
  prevPage,
  nextPage,
  onPage,
  leftText,
}: PagingProps & { leftText: (n: number) => string }) {
  const t = useTranslations("exam.focus");
  const total = left.reduce((n, s) => n + s.left, 0);
  const here = page === "submit" ? t("pageSubmit") : t("pageSection", { n: page });

  return (
    <div className="flex items-center gap-2">
      <div className="w-20 shrink-0">
        {prevPage !== null && (
          <Button variant="secondary" size="sm" onClick={() => onPage(prevPage)}>
            {t("prev", { n: prevPage })}
          </Button>
        )}
      </div>
      <details className="min-w-0 flex-1 text-center">
        <summary className="cursor-pointer list-none truncate py-1.5 text-sm font-semibold [&::-webkit-details-marker]:hidden">
          {here}・{leftText(total)}
          {" ▴"}
        </summary>
        {/* 往上展開，蓋在內容上面 */}
        <div className="absolute inset-x-0 bottom-full max-h-[60vh] overflow-y-auto border-t border-border bg-background p-3 text-left">
          <ExamSteps
            variant="menu"
            left={left}
            page={page}
            playing={playing}
            onPage={onPage}
          />
        </div>
      </details>
      <div className="flex w-20 shrink-0 justify-end">
        {nextPage !== null && (
          <Button variant="secondary" size="sm" onClick={() => onPage(nextPage)}>
            {nextPage === "submit" ? t("toSubmit") : t("next", { n: nextPage })}
          </Button>
        )}
      </div>
    </div>
  );
}
