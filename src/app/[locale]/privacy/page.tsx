import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { PrivacyPolicy } from "@/presentation/components/PrivacyPolicy";
import { env } from "@/infrastructure/config/env";
import { asLocale, seoMetadata } from "@/app/lib/seo";

/** 公開、可收錄（#392）：Google 登入的 Branding 要填這一頁的網址 */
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
    path: "/privacy",
    title: t("privacy.metaTitle"),
    description: t("privacy.metaDescription"),
    siteName: t("common.brand"),
  });
}

export default function PrivacyPage() {
  return (
    <>
      <DocumentTitle id="privacy.metaTitle" />
      <PrivacyPolicy contactHref={env.feedbackFormUrl} />
    </>
  );
}
