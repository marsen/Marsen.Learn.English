const CODE = /^[A-Z0-9_]{2,40}$/;

/**
 * 從錯誤（和它包著的錯誤）找出錯誤代碼，例如 PostgreSQL 的 23505、連線的 ENOTFOUND；找不到回 UNKNOWN。
 * 只回代碼：錯誤訊息裡可能有連線字串、SQL 參數，GitHub Actions 的紀錄外人看得到。
 */
export function errorCode(error: unknown): string {
  let e: unknown = error;
  for (let depth = 0; depth < 8 && typeof e === "object" && e !== null; depth++) {
    const { code, cause, sourceError } = e as Record<string, unknown>;
    if (typeof code === "string" && CODE.test(code)) return code;
    // Neon 的驅動把連線錯誤放在 sourceError
    e = cause ?? sourceError;
  }
  return "UNKNOWN";
}
