import { defineConfig } from "vitest/config";
import { fileURLToPath } from "node:url";

export default defineConfig({
  test: {
    environment: "node",
    // e2e（e2e/*.spec.ts，Playwright）不在這裡：要連 dev 資料庫、起網站，用 pnpm e2e:guest 跑（#378）
    include: [
      "src/**/*.test.{ts,tsx}",
      "workers/**/*.test.ts",
      "scripts/**/*.test.mjs",
      // e2e 的純函式（要填什麼、預期分數）；Playwright 的 *.spec.ts 不在這裡
      "e2e/**/*.test.ts",
    ],
    setupFiles: ["./vitest.setup.ts"],
  },
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
});
