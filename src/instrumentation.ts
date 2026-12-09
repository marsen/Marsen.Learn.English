/**
 * 伺服器啟動時執行一次（Next.js 規定的位置）。
 * 只在 Node.js 執行環境做環境變數檢查（用到 process.exit，Edge 不支援，所以分檔動態載入）。
 */
export async function register() {
  if (process.env.NEXT_RUNTIME === "nodejs") {
    const { checkEnvOnStartup } = await import("@/infrastructure/config/startupCheck");
    await checkEnvOnStartup();
  }
}
