// 清理統計明細（#402）前的防呆：決定連哪個資料庫，不確定就中止。純函式，不連線；訊息不帶任何設定值。
import { checkResetTarget, prepareE2eEnv } from "../e2e/resetGuard.mjs";

type Env = Record<string, string | undefined>;
/** dev 的設定檔內容（readEnvFiles 的結果） */
export type DevEnvFiles = { local: Record<string, string>; e2e: Record<string, string> };
export type Target =
  | { ok: true; mode: "dev" | "production"; databaseUrl: string }
  | { ok: false; reason: string };

const stop = (reason: string): Target => ({ ok: false, reason });

/** dev：跟 pnpm db:seed 同一個防呆，DATABASE_URL 的主機要等於 E2E_RESET_DB_HOST */
export function devTarget(shell: Env, files: DevEnvFiles): Target {
  const t = checkResetTarget(prepareE2eEnv({ shell, ...files }));
  return t.ok ? { ok: true, mode: "dev", databaseUrl: t.databaseUrl } : t;
}

/** 正式：只有 GitHub Actions 在 main 上跑才放行（deploy.yml），本機一定不行 */
function productionTarget(env: Env): Target {
  if (env.GITHUB_ACTIONS !== "true")
    return stop(
      "--production 只給 GitHub Actions 的 Deploy 用（GITHUB_ACTIONS 不是 true）",
    );
  if (env.GITHUB_REF !== "refs/heads/main")
    return stop("--production 只能在 main 上跑（GITHUB_REF 不是 refs/heads/main）");
  const databaseUrl = env.DATABASE_URL?.trim();
  if (!databaseUrl) return stop("DATABASE_URL 沒設定（GitHub Secret）");
  if (!URL.canParse(databaseUrl)) return stop("DATABASE_URL 的格式不對");
  return { ok: true, mode: "production", databaseUrl };
}

/**
 * pnpm db:cleanup 要連哪個資料庫。
 * readDevFiles 只有 dev 才會呼叫：--production 不讀任何 .env*。
 */
export function cleanupTarget(
  args: readonly string[],
  shell: Env,
  readDevFiles: () => DevEnvFiles,
): Target {
  if (args.length === 0) return devTarget(shell, readDevFiles());
  if (args.length === 1 && args[0] === "--production") return productionTarget(shell);
  return stop("參數不對：dev 不用參數；--production 只給 GitHub Actions 用");
}
