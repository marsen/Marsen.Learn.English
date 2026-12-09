"use client";

import { useTranslations } from "next-intl";
import type { AttemptResultView } from "@/application/exam/examResult";
import { ResultCard } from "./ResultCard";

/** 批改結果：分數，再來一題一張卡；完整考卷照 Section 分組 */
export function ExamResult({ result }: { result: AttemptResultView }) {
  const t = useTranslations();
  const sectionScore = (s: AttemptResultView["sections"][number]) =>
    t("result.sectionScore", { n: s.section, correct: s.correct, total: s.total });
  const groups =
    result.sections.length > 0
      ? result.sections.map((s) => ({
          key: String(s.section),
          heading: sectionScore(s) as string | null,
          items: result.results.filter((r) => r.section === s.section),
        }))
      : [{ key: "all", heading: null, items: result.results }];
  // 分組時對不到段的題目（題目卷格式不認得）放最後，不讓它消失
  const grouped = new Set(groups.flatMap((g) => g.items));
  const rest = result.results.filter((r) => !grouped.has(r));
  if (rest.length > 0) groups.push({ key: "rest", heading: null, items: rest });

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
        {result.sections.length > 0 && (
          <ul className="mt-3 grid gap-1 text-sm">
            {result.sections.map((s) => (
              <li key={s.section}>{sectionScore(s)}</li>
            ))}
          </ul>
        )}
      </div>
      {groups.map((g) => (
        <section key={g.key} className="grid gap-3">
          {g.heading && <h2 className="font-semibold">{g.heading}</h2>}
          <ol className="grid gap-3">
            {g.items.map((r) => (
              <ResultCard key={r.questionId} r={r} />
            ))}
          </ol>
        </section>
      ))}
    </div>
  );
}
