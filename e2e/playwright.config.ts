import { defineConfig } from "@playwright/test";

/**
 * 路人主線實跑（#378）。由 scripts/e2e-guest.mjs（pnpm e2e:guest）在重建 dev 資料庫後呼叫，不進 pnpm test、不進 CI。
 * 網站自己起在 3378（不碰 3100），跑完不論成敗 Playwright 都會關掉它。
 * 不自動重試：不穩就是壞了，要看得到。
 */
const PORT = 3378;

export default defineConfig({
  testDir: ".",
  testMatch: "*.spec.ts",
  outputDir: ".output/test-results",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 180_000,
  expect: { timeout: 30_000 },
  reporter: [["list"], ["./summaryReporter.ts"]],
  use: {
    baseURL: `http://localhost:${PORT}`,
    screenshot: "only-on-failure",
    trace: "off",
    video: "off",
  },
  projects: [
    {
      name: "desktop",
      use: { browserName: "chromium", viewport: { width: 1280, height: 800 } },
    },
    {
      name: "mobile-375",
      use: {
        browserName: "chromium",
        viewport: { width: 375, height: 812 },
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
  webServer: {
    command: `pnpm exec next dev -p ${PORT}`,
    cwd: "..",
    // 不連資料庫的路由：只確認網站起來了、環境變數檢查過了（第一次編譯考卷頁算在第一步裡）
    url: `http://localhost:${PORT}/robots.txt`,
    reuseExistingServer: false,
    timeout: 180_000,
    stdout: "ignore",
    stderr: "pipe",
  },
});
