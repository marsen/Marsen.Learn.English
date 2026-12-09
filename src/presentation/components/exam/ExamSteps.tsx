"use client";

import { useTranslations } from "next-intl";

/** 完整考卷的分頁：段號，或最後的交卷頁 */
export type ExamPage = number | "submit";

type Props = {
  /** 各段還有幾題沒填（unansweredBySection） */
  left: { section: number; left: number }[];
  page: ExamPage;
  /** 錄音正在播哪一段（只提示，不換頁） */
  playing: number | null;
  onPage: (page: ExamPage) => void;
  /** row：電腦一排（放在頂端狀態列）；menu：手機一格一列（放在底部列點開的清單） */
  variant: "row" | "menu";
};

type StepData = { page: ExamPage; name: string; status: string; done: boolean };

/**
 * 一步的按鈕。放在 ExamSteps 外面：放在裡面每次重畫都是新的元件型別，
 * 錄音播放時（timeupdate 每次重畫）按鈕會整顆拆掉重建，點擊落空、焦點掉回 body。
 */
function Step({
  s,
  i,
  current,
  playing,
  audioHere,
  onPage,
  full,
}: {
  s: StepData;
  i: number;
  current: boolean;
  playing: boolean;
  audioHere: string;
  onPage: (page: ExamPage) => void;
  full?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={(e) => {
        // 手機：選了就收起來
        e.currentTarget.closest("details")?.removeAttribute("open");
        onPage(s.page);
      }}
      aria-current={current ? "step" : undefined}
      data-step={s.page}
      className={`flex min-w-0 items-center gap-1 rounded-full px-2.5 py-1 text-left text-xs ring-1 ring-inset ${current ? "bg-primary-soft font-semibold ring-primary" : "ring-border hover:bg-muted"} ${full ? "w-full" : ""}`}
    >
      <span>{String.fromCodePoint(0x2460 + i)}</span>
      <span className="truncate">{s.name}</span>
      {s.status && (
        <span className={s.done ? "text-accent" : "text-muted-foreground"}>
          {s.done ? s.status : `・${s.status}`}
        </span>
      )}
      {playing && (
        <span className="text-primary-hover" aria-label={audioHere}>
          {" ♪"}
        </span>
      )}
    </button>
  );
}

/**
 * 考試頁的步驟條：S1→S2→S3→S4→交卷，每一步標「剩 n 題沒填」或 ✓，♪ 標錄音在哪段。
 * 上面一行寫「正在看 Section n・♪ 錄音在 Section m」，兩個段號寫法不同才不會混淆。
 * 電腦一排放在頂端；手機放在底部列（ExamBottomBar）點開的清單裡。
 *
 * 長相照 admin/review/StepBar.tsx（審稿頁），狀態和翻譯不同所以先不共用；同樣子第三次出現再抽共用元件。
 */
export function ExamSteps({ left, page, playing, onPage, variant }: Props) {
  const t = useTranslations("exam.paging");
  const steps: StepData[] = [
    ...left.map((s) => ({
      page: s.section,
      name: t("sectionN", { n: s.section }),
      status: s.left > 0 ? t("left", { count: s.left }) : "✓",
      done: s.left === 0,
    })),
    { page: "submit" as const, name: t("submitTitle"), status: "", done: false },
  ];
  const where = [
    page === "submit" ? t("viewingSubmit") : t("viewing", { n: page }),
    playing !== null ? t("audioAt", { n: playing }) : null,
  ]
    .filter(Boolean)
    .join("・");

  const stepProps = (s: StepData) => ({
    current: s.page === page,
    playing: playing !== null && s.page === playing,
    audioHere: t("audioHere"),
    onPage,
  });

  if (variant === "menu")
    return (
      <nav aria-label={t("steps")} data-exam-steps className="grid gap-1">
        <p className="text-sm font-semibold">{where}</p>
        <ol className="grid gap-1">
          {steps.map((s, i) => (
            <li key={String(s.page)}>
              <Step s={s} i={i} {...stepProps(s)} full />
            </li>
          ))}
        </ol>
      </nav>
    );

  return (
    <nav aria-label={t("steps")} data-exam-steps className="grid gap-1.5">
      <p className="text-sm">{where}</p>
      <ol className="flex flex-wrap items-center gap-1.5">
        {steps.map((s, i) => (
          <li key={String(s.page)} className="flex items-center gap-1.5">
            {i > 0 && <span className="text-muted-foreground">›</span>}
            <Step s={s} i={i} {...stepProps(s)} />
          </li>
        ))}
      </ol>
    </nav>
  );
}
