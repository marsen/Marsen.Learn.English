"use client";

import { useTranslations } from "next-intl";
import type { LandingDemoView } from "@/application/exam/landingDemo";
import { LANDING as L } from "@/presentation/content/landing";
import { Reveal } from "@/presentation/components/Reveal";
import { FeedbackLink } from "@/presentation/components/FeedbackLink";
import { PrivacyLink } from "@/presentation/components/PrivacyLink";
import { DemoQuestion } from "./DemoQuestion";
import { FeatureIcon } from "./icons";
import { LandingNav } from "./LandingNav";
import { LocaleAnchor } from "@/presentation/components/LocaleLink";

const cta =
  "rounded-full px-7 py-3.5 text-center font-medium transition hover:scale-105 shadow-sm";

/**
 * 手機（md 以下）用比較小的間距讓頁面短一點；電腦（md:）維持原本的樣子。
 * section：上下留白；gap：標題和內容之間。
 */
const section = "py-12 md:py-24";
const sectionTitle = "text-2xl font-bold md:text-3xl";

/** 首頁（Landing Page）。文字在翻譯檔 landing.*，結構在 presentation/content/landing.ts。 */
export function LandingPage({
  examHref,
  loginHref,
  dashboardHref,
  demo,
  feedbackHref,
}: {
  examHref: string;
  loginHref: string;
  /** 已登入時給：導覽列改成「我的總覽」「開始練習」 */
  dashboardHref?: string;
  /** 「先試做一題」的錄音與題目 */
  demo: LandingDemoView;
  /** 意見回饋表單；沒有就不顯示連結 */
  feedbackHref?: string;
}) {
  const t = useTranslations("landing");
  const brand = useTranslations("common")("brand");
  return (
    <>
      <LandingNav
        examHref={examHref}
        loginHref={loginHref}
        dashboardHref={dashboardHref}
      />
      <main id="top">
        {/* Hero */}
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-5 pt-8 pb-12 md:grid-cols-2 md:py-28">
          <Reveal>
            <p className="mb-4 inline-flex items-center gap-2 rounded-full bg-primary-soft/70 px-3 py-1 text-sm text-primary-hover">
              <span className="h-1.5 w-1.5 rounded-full bg-primary" /> {t("hero.badge")}
            </p>
            <h1 className="text-4xl leading-tight font-bold md:text-5xl">
              {t("hero.titleLine1")}
              <br />
              {t("hero.titleLine2")}
            </h1>
            <p className="mt-4 max-w-md text-lg text-muted-foreground md:mt-6">
              {t("hero.lead")}
            </p>
            {/* 手機兩個按鈕直排、整寬；電腦並排 */}
            <div className="mt-6 flex flex-col gap-3 md:mt-10 md:flex-row md:flex-wrap md:items-center md:gap-4">
              <LocaleAnchor
                href={examHref}
                className={`${cta} bg-primary text-primary-foreground hover:bg-primary-hover`}
              >
                {t("hero.cta")}
              </LocaleAnchor>
              <LocaleAnchor
                href="#demo"
                className="rounded-full px-5 py-3.5 text-center font-medium text-heading ring-1 ring-border transition ring-inset hover:bg-primary-soft/60 md:ring-0"
              >
                {t("hero.secondary")}
              </LocaleAnchor>
            </div>
            <p className="mt-4 text-sm text-muted-foreground md:mt-6">{t("hero.note")}</p>
          </Reveal>

          {/* 插圖佔位：手機不顯示，讓特色早點出現 */}
          <Reveal className="max-md:hidden">
            <div className="relative mx-auto aspect-square w-full max-w-md rounded-[2rem] border-2 border-dashed border-primary/40 bg-gradient-to-br from-card to-primary-soft/40 p-8">
              <div className="absolute -top-3 -right-3 rotate-6 rounded-2xl bg-surface px-4 py-2 text-sm text-muted-foreground shadow-sm">
                🎧 {t("hero.playingTag")}
              </div>
              <div className="flex h-full flex-col items-center justify-center text-center">
                <svg
                  viewBox="0 0 120 120"
                  className="h-32 w-32 text-primary/70"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={4}
                  strokeLinecap="round"
                  aria-hidden="true"
                >
                  <path d="M22 70v-8a38 38 0 0 1 76 0v8" />
                  <rect
                    x="14"
                    y="68"
                    width="20"
                    height="30"
                    rx="8"
                    className="fill-primary-soft"
                  />
                  <rect
                    x="86"
                    y="68"
                    width="20"
                    height="30"
                    rx="8"
                    className="fill-primary-soft"
                  />
                  <circle cx="48" cy="58" r="3" className="fill-primary" stroke="none" />
                  <circle cx="72" cy="58" r="3" className="fill-primary" stroke="none" />
                  <path d="M52 70q8 6 16 0" />
                </svg>
                <p className="mt-6 text-sm font-medium text-primary-hover">
                  {t("hero.illustration")}
                </p>
              </div>
            </div>
          </Reveal>
        </section>

        {/* 特色 */}
        <section id="features" className={`bg-surface/60 ${section}`}>
          <div className="mx-auto max-w-6xl px-5">
            <Reveal className="mx-auto max-w-2xl text-center">
              <h2 className={sectionTitle}>{t("features.title")}</h2>
              <p className="mt-3 text-muted-foreground md:mt-4">{t("features.lead")}</p>
            </Reveal>
            <div className="mt-8 grid gap-3 sm:grid-cols-2 md:mt-14 md:gap-6 lg:grid-cols-4">
              {L.features.map((f) => (
                <Reveal
                  as="article"
                  key={f.key}
                  // 手機：圖示在左、文字在右；電腦：圖示在上
                  className="flex items-start gap-4 rounded-3xl border border-border bg-background p-5 md:block md:p-7"
                >
                  <div
                    className={`grid h-12 w-12 shrink-0 place-items-center rounded-2xl md:mb-5 ${
                      f.tone === "accent"
                        ? "bg-accent-soft text-accent-hover"
                        : "bg-primary-soft text-primary-hover"
                    }`}
                  >
                    <FeatureIcon name={f.icon} />
                  </div>
                  <div>
                    <h3 className="font-semibold">
                      {t(`features.items.${f.key}.title`)}
                    </h3>
                    <p className="mt-1 text-sm text-muted-foreground md:mt-2">
                      {t(`features.items.${f.key}.body`)}
                    </p>
                  </div>
                </Reveal>
              ))}
            </div>
          </div>
        </section>

        {/* 怎麼練 */}
        <section id="how" className={section}>
          <div className="mx-auto max-w-5xl px-5">
            <Reveal>
              <h2 className={`text-center ${sectionTitle}`}>{t("steps.title")}</h2>
            </Reveal>
            {/* 手機：數字在左、文字在右；電腦：三欄、數字在上置中 */}
            <ol className="mt-8 grid gap-6 md:mt-14 md:grid-cols-3 md:gap-10">
              {L.steps.map((s, i) => (
                <Reveal
                  as="li"
                  key={s}
                  className="flex items-start gap-4 md:block md:text-center"
                >
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-primary text-base font-bold text-primary-foreground md:mx-auto md:h-14 md:w-14 md:text-xl">
                    {i + 1}
                  </span>
                  <div>
                    <h3 className="font-semibold md:mt-5">
                      {t(`steps.items.${s}.title`)}
                    </h3>
                    <p className="mt-1 text-sm text-muted-foreground md:mt-2">
                      {t(`steps.items.${s}.body`)}
                    </p>
                  </div>
                </Reveal>
              ))}
            </ol>
          </div>
        </section>

        {/* 試做一題 */}
        <section id="demo" className={`bg-surface/60 ${section}`}>
          <div className="mx-auto max-w-3xl px-5">
            <Reveal className="text-center">
              <h2 className={sectionTitle}>{t("demo.title")}</h2>
              <p className="mt-3 text-muted-foreground md:mt-4">{t("demo.lead")}</p>
            </Reveal>
            <Reveal className="mt-8 md:mt-12">
              <DemoQuestion demo={demo} examHref={examHref} />
            </Reveal>
          </div>
        </section>

        {/* 常見問題 */}
        <section id="faq" className={section}>
          <div className="mx-auto max-w-3xl px-5">
            <Reveal>
              <h2 className={`text-center ${sectionTitle}`}>{t("faq.title")}</h2>
            </Reveal>
            <div className="mt-8 space-y-3 md:mt-12">
              {L.faq.map((f) => (
                <Reveal key={f}>
                  {/* 內距放在 summary 上：整張卡（含留白）都點得到，不是只有文字 */}
                  <details className="group rounded-2xl border border-border bg-surface">
                    <summary className="flex cursor-pointer list-none items-center justify-between gap-4 px-5 py-4 font-medium text-heading md:px-6 md:py-5">
                      {t(`faq.items.${f}.q`)}
                      <span className="shrink-0 text-primary transition group-open:rotate-45">
                        ＋
                      </span>
                    </summary>
                    <p className="-mt-1 px-5 pb-4 text-muted-foreground md:-mt-2 md:px-6 md:pb-5">
                      {t(`faq.items.${f}.a`)}
                    </p>
                  </details>
                </Reveal>
              ))}
            </div>
          </div>
        </section>

        {/* 最後 CTA */}
        <section className="px-5 pb-12 md:pb-24">
          <Reveal className="mx-auto max-w-4xl rounded-[2rem] bg-gradient-to-br from-primary-soft via-card to-accent-soft px-6 py-10 text-center md:px-8 md:py-16">
            <h2 className={sectionTitle}>{t("finalCta.title")}</h2>
            <p className="mx-auto mt-4 max-w-md text-muted-foreground">
              {t("finalCta.lead")}
            </p>
            <LocaleAnchor
              href={examHref}
              className={`mt-8 inline-block md:mt-10 ${cta} bg-accent text-accent-foreground hover:bg-accent-hover`}
            >
              {t("finalCta.cta")}
            </LocaleAnchor>
          </Reveal>
        </section>
      </main>

      <footer className="border-t border-border py-10 text-center text-sm text-muted-foreground">
        <p>{t("footer.disclaimer")}</p>
        <p className="mt-2 flex flex-wrap items-center justify-center gap-x-4">
          {feedbackHref && <FeedbackLink href={feedbackHref} />}
          <PrivacyLink />
        </p>
        <p className="mt-2">© {brand}</p>
      </footer>
    </>
  );
}
