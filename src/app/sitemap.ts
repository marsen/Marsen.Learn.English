import type { MetadataRoute } from "next";
import { env } from "@/infrastructure/config/env";
import { getTrialExam } from "@/infrastructure/di/examSetContainer";
import { sitemapEntries } from "@/app/lib/seo";

// SITE_URL 執行時才有（建置時是佔位值）、公開考卷會換，所以每次請求才產生
export const dynamic = "force-dynamic";

/** 可收錄的頁面：首頁、考卷清單、隱私權政策、公開考卷（有設定才列；路人只看得到這一張） */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const trial = await getTrialExam().execute();
  const paths = [
    "/",
    "/exam",
    "/privacy",
    ...(trial ? [`/exam/${encodeURIComponent(trial.setId)}`] : []),
  ];
  return sitemapEntries(env.siteUrl, paths);
}
