/**
 * 集中管理環境變數（infrastructure/config）。
 * - 模組載入時就用 Zod 驗證，缺必要變數立刻拋錯（fail-fast）。
 * - 不在程式裡寫預設值；預設值放 .env.local / .env.example。
 * - 其他模組一律 import `env`，不直接讀 process.env。
 * - 伺服器啟動時由 src/instrumentation.ts 載入，缺值就啟動失敗（不等第一個請求）。
 */
import path from "node:path";
import { z } from "zod";

/** 正整數（環境變數是字串；空字串、小數、0、負數都不行） */
const positiveInt = z
  .string()
  .regex(/^[1-9]\d*$/)
  .transform(Number);

const schema = z.object({
  // 站台對外網址
  SITE_URL: z.string().url(),
  // 資料庫（Neon）；本機和正式環境都一定要有，沒有就啟動失敗
  DATABASE_URL: z.string().min(1),
  AUTH_SECRET: z.string().min(1),
  AUTH_TOKEN_TTL: z.string().min(1),
  // 寄信（Resend）；沒設定時改用開發用寄信（只限非正式環境）
  RESEND_API_KEY: z.string().min(1).optional(),
  MAIL_FROM: z.string().min(1).optional(),
  // 用 Google 登入（#386）；兩個要一起設定，沒設＝登入頁沒有 Google 按鈕
  GOOGLE_CLIENT_ID: z.string().min(1).optional(),
  GOOGLE_CLIENT_SECRET: z.string().min(1).optional(),
  // 本機開發：上傳的音檔存在這個資料夾（相對專案根目錄）；沒設定 R2 時一定要有
  AUDIO_LOCAL_DIR: z.string().min(1).optional(),
  // 錄音存 Cloudflare R2（四個要一起設定）；有設定就優先用 R2
  R2_ACCOUNT_ID: z.string().min(1).optional(),
  R2_ACCESS_KEY_ID: z.string().min(1).optional(),
  R2_SECRET_ACCESS_KEY: z.string().min(1).optional(),
  R2_BUCKET: z.string().min(1).optional(),
  // 錄音經 Cloudflare 各地節點送出（workers/audio-gate）；要先設定 R2，兩個要一起設定
  AUDIO_CDN_BASE: z.string().url().optional(),
  AUDIO_PASS_SECRET: z.string().min(16).optional(),
  // 工作室（#291，/studio）：出題工具的 results 資料夾（絕對路徑，或相對專案根目錄）。
  // 只在本機用：正式環境（NODE_ENV=production）就算設了也不開；沒設＝沒有工作室
  STUDIO_QG_RESULTS: z.string().min(1).optional(),
  // 考生頁面的「意見回饋」連結（Google 表單網址）；沒設＝不顯示連結
  FEEDBACK_FORM_URL: z.string().url().optional(),
  // 登入碼寄送上限（#349）；必填，正式環境 60／5／20（見 docs/deploy-cloud-run.md）
  LOGIN_EMAIL_COOLDOWN_SECONDS: positiveInt,
  LOGIN_EMAIL_MAX_PER_HOUR: positiveInt,
  LOGIN_IP_MAX_PER_HOUR: positiveInt,
  // 題組下架後幾秒才能同編號覆蓋（#364）；必填，正式環境 3600，本機可設幾秒
  SET_UNLIST_WAIT_SECONDS: positiveInt,
  // 新會員註冊送幾份考卷（#370）；必填，正式環境 3
  SIGNUP_GRANT_COUNT: positiveInt,
  // 邀請朋友最多拿幾份考卷（#354，累計）；必填，正式環境 5
  INVITE_GRANT_MAX: positiveInt,
  NODE_ENV: z.enum(["development", "production", "test"]).optional(),
});

const parsed = schema.safeParse(process.env);

if (!parsed.success) {
  const missing = Object.keys(parsed.error.flatten().fieldErrors);
  throw new Error(
    `[env] Missing or invalid environment variables: ${missing.join(", ")}`,
  );
}

const _env = parsed.data;

const r2Values = [
  _env.R2_ACCOUNT_ID,
  _env.R2_ACCESS_KEY_ID,
  _env.R2_SECRET_ACCESS_KEY,
  _env.R2_BUCKET,
];
if (r2Values.some(Boolean) && !r2Values.every(Boolean)) {
  throw new Error(
    "[env] R2_ACCOUNT_ID、R2_ACCESS_KEY_ID、R2_SECRET_ACCESS_KEY、R2_BUCKET 要一起設定",
  );
}
if (Boolean(_env.AUDIO_CDN_BASE) !== Boolean(_env.AUDIO_PASS_SECRET)) {
  throw new Error("[env] AUDIO_CDN_BASE、AUDIO_PASS_SECRET 要一起設定");
}
if (_env.AUDIO_CDN_BASE && !r2Values.every(Boolean)) {
  throw new Error("[env] 用 AUDIO_CDN_BASE 之前要先設定 R2（錄音存在 R2）");
}
if (Boolean(_env.GOOGLE_CLIENT_ID) !== Boolean(_env.GOOGLE_CLIENT_SECRET)) {
  throw new Error("[env] GOOGLE_CLIENT_ID、GOOGLE_CLIENT_SECRET 要一起設定");
}

const isProduction = _env.NODE_ENV === "production";

export const env = {
  siteUrl: _env.SITE_URL,
  databaseUrl: _env.DATABASE_URL,
  authSecret: _env.AUTH_SECRET,
  authTokenTtl: _env.AUTH_TOKEN_TTL,
  resendApiKey: _env.RESEND_API_KEY,
  mailFrom: _env.MAIL_FROM,
  /** 用 Google 登入；沒設就是 undefined（按鈕不出現） */
  googleLogin:
    _env.GOOGLE_CLIENT_ID && _env.GOOGLE_CLIENT_SECRET
      ? { clientId: _env.GOOGLE_CLIENT_ID, clientSecret: _env.GOOGLE_CLIENT_SECRET }
      : undefined,
  audioLocalDir: _env.AUDIO_LOCAL_DIR,
  r2:
    _env.R2_ACCOUNT_ID &&
    _env.R2_ACCESS_KEY_ID &&
    _env.R2_SECRET_ACCESS_KEY &&
    _env.R2_BUCKET
      ? {
          accountId: _env.R2_ACCOUNT_ID,
          accessKeyId: _env.R2_ACCESS_KEY_ID,
          secretAccessKey: _env.R2_SECRET_ACCESS_KEY,
          bucket: _env.R2_BUCKET,
        }
      : undefined,
  audioCdn:
    _env.AUDIO_CDN_BASE && _env.AUDIO_PASS_SECRET
      ? { base: _env.AUDIO_CDN_BASE, secret: _env.AUDIO_PASS_SECRET }
      : undefined,
  isProduction,
  loginSendLimits: {
    emailCooldownSeconds: _env.LOGIN_EMAIL_COOLDOWN_SECONDS,
    emailMaxPerHour: _env.LOGIN_EMAIL_MAX_PER_HOUR,
    ipMaxPerHour: _env.LOGIN_IP_MAX_PER_HOUR,
  },
  feedbackFormUrl: _env.FEEDBACK_FORM_URL,
  setUnlistWaitMs: _env.SET_UNLIST_WAIT_SECONDS * 1000,
  signupGrantCount: _env.SIGNUP_GRANT_COUNT,
  inviteGrantMax: _env.INVITE_GRANT_MAX,
  /** 工作室：不是正式環境、而且設了出題資料夾才有（兩個條件都在這裡判斷，正式環境不可能打開） */
  studio:
    !isProduction && _env.STUDIO_QG_RESULTS
      ? {
          resultsDir: path.resolve(/*turbopackIgnore: true*/ _env.STUDIO_QG_RESULTS),
          generatorDir: path.resolve(/*turbopackIgnore: true*/ "generator"),
        }
      : undefined,
} as const;

/** 給子程序（出題工具）用的環境變數：沿用網站自己的（PATH 等），再加上指定的 */
export function childProcessEnv(extra: Record<string, string>): NodeJS.ProcessEnv {
  return { ...process.env, ...extra };
}
