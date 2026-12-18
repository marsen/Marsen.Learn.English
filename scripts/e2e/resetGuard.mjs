// 路人主線實跑（#378）的防呆：重建資料庫前確認連的是 dev branch，不是就中止。
// 純函式，不連線、不讀檔；訊息不帶任何設定值（連線字串、主機名稱都不印）。

const R2_KEYS = [
  "R2_ACCOUNT_ID",
  "R2_ACCESS_KEY_ID",
  "R2_SECRET_ACCESS_KEY",
  "R2_BUCKET",
];

/**
 * @param {Record<string, string | undefined>} env
 * @returns {{ ok: true; databaseUrl: string; audioDir: string } | { ok: false; reason: string }}
 */
export function checkResetTarget(env) {
  const databaseUrl = env.DATABASE_URL?.trim();
  if (!databaseUrl)
    return {
      ok: false,
      reason: "DATABASE_URL 沒設定（.env.local 不存在或沒填）。只能連 Neon 的 dev branch",
    };
  const allowedHost = env.E2E_RESET_DB_HOST?.trim().toLowerCase();
  if (!allowedHost)
    return {
      ok: false,
      reason:
        "E2E_RESET_DB_HOST 沒設定。這個腳本會清空資料庫，請在 .env.local 填 dev branch 的主機名稱（DATABASE_URL 裡 @ 後面、/ 前面那段）才會放行",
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
  const r2 = R2_KEYS.filter((k) => env[k]?.trim());
  if (r2.length > 0)
    return {
      ok: false,
      reason: `有設定 ${r2.join("、")}：錄音會存到 Cloudflare R2（可能是正式的存放空間），不跑。請在跑這個腳本時拿掉 R2 設定`,
    };
  const audioDir = env.AUDIO_LOCAL_DIR?.trim();
  if (!audioDir)
    return {
      ok: false,
      reason: "AUDIO_LOCAL_DIR 沒設定：範例考卷的錄音要放在本機資料夾",
    };
  return { ok: true, databaseUrl, audioDir };
}
