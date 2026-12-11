import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { LandingPage } from "@/presentation/components/landing/LandingPage";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { getTrialExam } from "@/infrastructure/di/examSetContainer";
import { env } from "@/infrastructure/config/env";
import { asLocale, seoMetadata } from "@/app/lib/seo";
import { toLandingDemoView } from "@/application/exam/landingDemo";
import landingDemo from "@/presentation/content/landingDemo.json";

/** 首頁示意題（public/landing-demo/，由 pnpm demo:make 產生） */
const DEMO = toLandingDemoView(landingDemo, "/landing-demo/audio.mp3");

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const locale = asLocale((await params).locale);
  const t = await getTranslations({ locale });
  return seoMetadata({
    siteUrl: env.siteUrl,
    locale,
    path: "/",
    title: t("landing.metaTitle"),
    description: t("landing.metaDescription"),
    siteName: t("common.brand"),
  });
}

export default async function HomePage() {
  const [account, trial] = await Promise.all([
    getCurrentAccount(),
    getTrialExam().execute(),
  ]);
  return (
    <>
      <DocumentTitle id="landing.metaTitle" />
      <LandingPage
        examHref={trial ? `/exam/${trial.setId}` : "/exam"}
        loginHref="/login"
        dashboardHref={account ? "/admin" : undefined}
        demo={DEMO}
        feedbackHref={env.feedbackFormUrl}
      />
    </>
  );
}
