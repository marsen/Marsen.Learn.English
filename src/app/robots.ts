import type { MetadataRoute } from "next";
import { env } from "@/infrastructure/config/env";
import { robotsRules } from "@/app/lib/seo";

// SITE_URL 執行時才有（建置時是佔位值），所以每次請求才產生
export const dynamic = "force-dynamic";

export default function robots(): MetadataRoute.Robots {
  return robotsRules(env.siteUrl);
}
