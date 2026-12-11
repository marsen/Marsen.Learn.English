import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

// 多語系：每個請求用哪種語言、載入哪份翻譯，設定在這個檔案
const withNextIntl = createNextIntlPlugin("./src/infrastructure/i18n/request.ts");

/**
 * 上傳請求（Server Action）的大小上限（Next 預設 1 MB）。
 * src/proxy.ts（#360）也會先讀請求內容，有自己的上限（proxyClientMaxBodySize，預設 10 MB），要設成一樣，
 * 不然超過 10 MB 的上傳會被截斷（「Unexpected end of form」）。測試：src/nextConfig.test.ts
 * 為什麼是 20 MB：上傳題組要帶錄音檔，一套約 3–4 MB，四個 section 的完整考卷約 13 MB，留一些餘裕。
 */
const UPLOAD_BODY_LIMIT = "20mb";

const nextConfig: NextConfig = {
  // 部署到 Cloud Run：打包成只含必要檔案的獨立伺服器（.next/standalone）
  output: "standalone",
  experimental: {
    // 上傳上限（說明見上面）
    serverActions: { bodySizeLimit: UPLOAD_BODY_LIMIT },
    proxyClientMaxBodySize: UPLOAD_BODY_LIMIT,
  },
};

export default withNextIntl(nextConfig);
