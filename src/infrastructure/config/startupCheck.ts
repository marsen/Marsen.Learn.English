/**
 * 伺服器啟動時檢查環境變數（由 src/instrumentation.ts 呼叫）。
 * 缺值或格式錯就結束程序，不要等第一個請求才掛（Cloud Run 會保留舊版）。
 * Next.js 只會把 instrumentation 的錯誤印出來、伺服器照樣開著回 500，所以要自己結束程序。
 */
export async function checkEnvOnStartup(): Promise<void> {
  try {
    await import("./env");
  } catch (error) {
    console.error(error);
    process.exit(1);
  }
}
