import { isAbsolute, join, resolve } from "node:path";

/**
 * dev 種子資料（#384）的設定：從呼叫端給的環境變數物件解析（不直接讀 process.env）。
 * - SEED_OWNER_EMAIL：Marsen 的帳號（管理員＋老師）；沒設就中止，不寫預設值
 * - SEED_QG_RESULTS：出題工具的 results 資料夾（只讀）；沒設用主 checkout 的 generator/results
 * - AUDIO_LOCAL_DIR：錄音放哪；相對路徑以主 checkout 為準，解析成絕對路徑
 */
export type SeedConfig = { ownerEmail: string; resultsDir: string; audioDir: string };

export function seedConfigFrom(
  env: Record<string, string | undefined>,
  /** 主 checkout（平常目錄）；相對路徑、預設路徑都以它為準 */
  mainDir: string,
): { ok: true; config: SeedConfig } | { ok: false; reason: string } {
  const ownerEmail = env.SEED_OWNER_EMAIL?.trim().toLowerCase();
  if (!ownerEmail)
    return {
      ok: false,
      reason:
        "SEED_OWNER_EMAIL 沒設定：請在平常目錄的 .env.e2e.local 寫一行 SEED_OWNER_EMAIL=<你登入用的 email>（管理員＋老師）",
    };
  const audio = env.AUDIO_LOCAL_DIR?.trim();
  if (!audio)
    return { ok: false, reason: "AUDIO_LOCAL_DIR 沒設定：錄音要放在本機資料夾" };
  const results = env.SEED_QG_RESULTS?.trim();
  const abs = (p: string) => (isAbsolute(p) ? p : resolve(mainDir, p));
  return {
    ok: true,
    config: {
      ownerEmail,
      resultsDir: results ? abs(results) : join(mainDir, "generator", "results"),
      audioDir: abs(audio),
    },
  };
}
