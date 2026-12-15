import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Page } from "@/presentation/components/ui/Page";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { ExamRunner } from "@/presentation/components/exam/ExamRunner";
import { ExamUnavailable } from "@/presentation/components/exam/ExamUnavailable";
import { FixedLocale } from "@/presentation/components/LocaleProvider";
import { EXAM_LOCALE } from "@/domain/i18n/locale";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { readGuestId } from "@/infrastructure/auth/guestKey";
import { redirect } from "next/navigation";
import { cache } from "react";
import { openExam } from "@/infrastructure/di/examSetContainer";
import { startExamAction, submitExamAction } from "@/app/actions/exam";
import { env } from "@/infrastructure/config/env";
import { asLocale, seoMetadata } from "@/app/lib/seo";
import { localePath } from "@/infrastructure/i18n/localePath";

/**
 * 能不能看在 OpenExam 判斷：路人開非公開考卷先去登入；登入後不能考顯示「不能考」（ExamUnavailable），
 * 不分不存在或沒權限，只有老師、管理員打開下架的會明講下架（#278）。
 * 開始後題組被下架、刪除：自己還有一場在考就只讓瀏覽器續交（#345）。
 * generateMetadata 和頁面共用同一次查詢（cache：同一個請求只查一次）
 */
const loadExam = cache(async (setId: string) => {
  const actor = await getCurrentAccount();
  return openExam().execute({
    actor,
    guestId: actor ? null : await readGuestId(),
    setId,
  });
});

/**
 * 可收錄（#360）：搜尋引擎是路人，只看得到唯一的公開考卷；其他考卷路人會被導去登入（登入頁 noindex）。
 * 打不開的（要登入、錯誤頁）不給考卷名稱
 */
export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; setId: string }>;
}): Promise<Metadata> {
  const { locale: raw, setId } = await params;
  const locale = asLocale(raw);
  const t = await getTranslations({ locale });
  const result = await loadExam(setId);
  if (!result.ok) return { title: t("exam.unavailable.title"), robots: { index: false } };
  const title = result.exam.title;
  return seoMetadata({
    siteUrl: env.siteUrl,
    locale,
    path: `/exam/${encodeURIComponent(setId)}`,
    title: t("exam.metaTitleOf", { title }),
    description: t("exam.metaDescription", { title }),
    siteName: t("common.brand"),
  });
}

export default async function ExamPage({
  params,
}: {
  params: Promise<{ setId: string }>;
}) {
  const { setId } = await params;
  const result = await loadExam(setId);
  if (!result.ok) {
    if (result.reason === "login")
      redirect(
        await localePath(`/login?redirect=${encodeURIComponent(`/exam/${setId}`)}`),
      );
    return <ExamUnavailable setId={setId} unlisted={result.reason === "unlisted"} />;
  }
  const exam = result.exam;

  return (
    <Page>
      <DocumentTitle id="exam.metaTitleOf" values={{ title: exam.title }} />
      {/* 考試介面（說明、作答中、交卷確認）固定英文，不跟語言切換走（#341）；網站頂列、頁籤標題照常切換 */}
      <FixedLocale locale={EXAM_LOCALE}>
        <ExamRunner
          setId={setId}
          title={exam.title}
          overview={{
            minutes: Math.max(1, Math.round(exam.totalSeconds / 60)),
            questions: exam.questionCount,
            sections: Math.max(1, exam.sections.length),
          }}
          canStart={result.canStart}
          audioUrl={`/exam/${setId}/audio`}
          start={startExamAction.bind(null, setId)}
          submit={submitExamAction}
        />
      </FixedLocale>
    </Page>
  );
}
