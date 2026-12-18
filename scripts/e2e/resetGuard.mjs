// 路人主線實跑（#378）的設定與防呆：組出這次要用的環境變數，重建資料庫前確認連的是 dev branch，不是就中止。
// 純函式，不連線、不讀檔；訊息不帶任何設定值（連線字串、主機名稱都不印）。

/** 錄音存 Cloudflare R2 的設定：這個腳本一律拿掉，錄音放本機（不會碰到 R2） */
export const DROPPED_KEYS = [
  "R2_ACCOUNT_ID",
  "R2_ACCESS_KEY_ID",
  "R2_SECRET_ACCESS_KEY",
  "R2_BUCKET",
  // 要先有 R2 才能設（src/infrastructure/config/env.ts），一起拿掉
  "AUDIO_CDN_BASE",
  "AUDIO_PASS_SECRET",
];

/** 沒設 AUDIO_LOCAL_DIR 時用這個（相對執行的目錄） */
export const DEFAULT_AUDIO_DIR = ".data/audio";

/**
 * 這次要用的環境變數：shell 的環境 ← .env.local 覆蓋 ← .env.e2e.local 覆蓋；
 * 再拿掉 R2 設定、補 AUDIO_LOCAL_DIR 預設值。
 * __NEXT_PROCESSED_ENV 讓 next dev 不再自己讀執行目錄的 .env*（@next/env 的內部旗標），
 * 網站拿到的就是這裡檢查過的這一份，不會把 R2 設定讀回去。
 * @param {{ shell: Record<string, string | undefined>; local: Record<string, string>; e2e: Record<string, string> }} input
 * @returns {Record<string, string>}
 */
export function prepareE2eEnv({ shell, local, e2e }) {
  /** @type {Record<string, string>} */
  const env = {};
  for (const [k, v] of Object.entries({ ...shell, ...local, ...e2e }))
    if (v !== undefined) env[k] = v;
  for (const k of DROPPED_KEYS) delete env[k];
  if (!env.AUDIO_LOCAL_DIR?.trim()) env.AUDIO_LOCAL_DIR = DEFAULT_AUDIO_DIR;
  env.__NEXT_PROCESSED_ENV = "true";
  return env;
}

/**
 * @param {Record<string, string | undefined>} env
 * @returns {{ ok: true; databaseUrl: string; audioDir: string } | { ok: false; reason: string }}
 */
export function checkResetTarget(env) {
  const databaseUrl = env.DATABASE_URL?.trim();
  if (!databaseUrl)
    return {
      ok: false,
      reason:
        "DATABASE_URL 沒設定（找不到 .env.local，或裡面沒填）。只能連 Neon 的 dev branch",
    };
  const allowedHost = env.E2E_RESET_DB_HOST?.trim().toLowerCase();
  if (!allowedHost)
    return {
      ok: false,
      reason:
        "E2E_RESET_DB_HOST 沒設定。這個腳本會清空資料庫，請在平常目錄建 .env.e2e.local，寫一行 E2E_RESET_DB_HOST=<dev branch 的主機名稱>（DATABASE_URL 裡 @ 後面、第一個 : 或 / 前面那段）才會放行",
    };
  let host;
  try {
    host = new URL(databaseUrl).hostname.toLowerCase();
  } catch {
    return { ok: false, reason: "DATABASE_URL 的格式不對，解析不出主機名稱" };
  }
  if (host !== allowedHost)
    return {
      ok: false,
      reason:
        "DATABASE_URL 的主機名稱跟 E2E_RESET_DB_HOST 不相符，可能連到別的資料庫（例如正式環境），不重建。E2E_RESET_DB_HOST 只填主機名稱，不含 postgresql://、帳號密碼、:port、/資料庫名稱",
    };
  if (env.NODE_ENV === "production")
    return { ok: false, reason: "NODE_ENV=production：正式環境不跑" };
  const r2 = DROPPED_KEYS.filter((k) => env[k]?.trim());
  if (r2.length > 0)
    return {
      ok: false,
      reason: `還有 ${r2.join("、")}：錄音會碰到 Cloudflare R2（可能是正式的存放空間），不跑（設定要先經過 prepareE2eEnv）`,
    };
  const audioDir = env.AUDIO_LOCAL_DIR?.trim();
  if (!audioDir)
    return {
      ok: false,
      reason: "AUDIO_LOCAL_DIR 沒設定：範例考卷的錄音要放在本機資料夾",
    };
  return { ok: true, databaseUrl, audioDir };
}
