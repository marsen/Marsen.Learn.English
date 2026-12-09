/**
 * 登入信寄送限制（Resend 免費版每天 100 封，要防止被灌爆）。
 * - 同一個 email：兩封至少隔幾秒、每小時最多幾封（`SendLimits`，由外層從環境變數讀進來）
 * - 同一個 IP：每小時最多幾封（換很多 email 灌信，靠這條擋）
 *   正式環境：冷卻 60 秒、email 5 封、IP 20 封（見 docs/deploy-cloud-run.md）
 * - 全站最近 24 小時達 95 封：不再寄給還沒有帳號的 email，留額度給已有帳號的人登入
 * - 全站最近 24 小時剛好寄到 50、80 封時通知管理員
 */
export type SendLimits = {
  /** 同一個 email 兩封至少隔幾秒 */
  emailCooldownSeconds: number;
  /** 同一個 email 每小時最多幾封 */
  emailMaxPerHour: number;
  /** 同一個 IP 每小時最多幾封 */
  ipMaxPerHour: number;
};
export const DAILY_SIGNUP_CUTOFF = 95;
export const DAILY_ALERT_THRESHOLDS = [50, 80] as const;
/** Resend 免費版每天上限（寫在通知信裡給管理員參考） */
export const PROVIDER_DAILY_LIMIT = 100;

export const HOUR_MS = 60 * 60_000;
export const DAY_MS = 24 * HOUR_MS;

export type SendFacts = {
  now: Date;
  /** 這個 email 上一封的時間 */
  lastSentToEmail: Date | null;
  /** 這個 email 最近 1 小時寄了幾封 */
  emailSentLastHour: number;
  /** 這個 IP 最近 1 小時寄了幾封；不知道 IP 時為 null（不檢查） */
  ipSentLastHour: number | null;
  /** 全站最近 24 小時寄了幾封 */
  sentLastDay: number;
  /** 這個 email 已經有帳號 */
  hasAccount: boolean;
};

/** 不能寄的原因（代碼）；畫面再轉成使用者的語言 */
export type SendBlock =
  | { code: "cooldown"; seconds: number }
  | { code: "emailHourlyLimit" }
  | { code: "ipHourlyLimit" }
  | { code: "signupsFull" };

/** 回傳不能寄的原因；可以寄回 null */
export function sendBlockReason(f: SendFacts, limits: SendLimits): SendBlock | null {
  if (f.lastSentToEmail) {
    const waited = (f.now.getTime() - f.lastSentToEmail.getTime()) / 1000;
    if (waited < limits.emailCooldownSeconds) {
      return {
        code: "cooldown",
        seconds: Math.ceil(limits.emailCooldownSeconds - waited),
      };
    }
  }
  if (f.emailSentLastHour >= limits.emailMaxPerHour) {
    return { code: "emailHourlyLimit" };
  }
  if (f.ipSentLastHour !== null && f.ipSentLastHour >= limits.ipMaxPerHour) {
    return { code: "ipHourlyLimit" };
  }
  if (!f.hasAccount && f.sentLastDay >= DAILY_SIGNUP_CUTOFF) {
    return { code: "signupsFull" };
  }
  return null;
}

/** 寄出這封之後（含這封）的全站 24 小時數量剛好碰到門檻，就回傳門檻值，要通知管理員 */
export function alertThresholdReached(sentLastDayIncludingThis: number): number | null {
  return (DAILY_ALERT_THRESHOLDS as readonly number[]).includes(sentLastDayIncludingThis)
    ? sentLastDayIncludingThis
    : null;
}
