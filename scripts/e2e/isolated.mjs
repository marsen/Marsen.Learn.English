// 路人主線實跑（#378）：在主 checkout（平常目錄）呼叫 pnpm e2e:guest 時，改到一個暫時的 worktree 跑。
// 平常目錄的 3100 有 next dev（同一個目錄只能有一個），而且它自己的 .env.local 有 R2，next dev 會讀回去；
// 所以這裡開一個 detached 的暫時 worktree（目前的 HEAD）→ 裝套件 → 在裡面跑完整流程 → 截圖複製回平常目錄 → 移除 worktree（失敗、中斷也移除）。
// 設定不複製進暫時 worktree：用 E2E_ENV_DIR 叫裡面的腳本只讀平常目錄的 .env.local／.env.e2e.local。
import { spawnSync } from "node:child_process";
import {
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  realpathSync,
  rmSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, join } from "node:path";

/** 暫時 worktree 資料夾名稱的開頭（清除前會再核對，免得刪錯地方） */
export const TEMP_PREFIX = "marsen-e2e-guest-";
/** 截圖與失敗紀錄的資料夾（相對 checkout，被 .gitignore 的 /e2e/.output/ 擋掉） */
export const OUTPUT_DIR = "e2e/.output";
/** 瀏覽器快取在平常目錄的 node_modules 裡（不進 git），暫時 worktree 每次都是新的，不用每次重新下載 */
export const BROWSERS_DIR = "node_modules/.cache/ms-playwright";

/** 不帶外面的 GIT_* 變數（git hook 裡跑時會有，會指到別的 repo） */
const gitEnv = () => {
  const env = { ...process.env };
  for (const k of Object.keys(env)) if (k.startsWith("GIT_")) delete env[k];
  return env;
};

/** 預設的執行方式：輸出直接給使用者看 */
const defaultExec = (cmd, args, { cwd, env, capture = false }) => {
  const r = spawnSync(cmd, args, {
    cwd,
    env,
    encoding: "utf8",
    stdio: capture ? ["ignore", "pipe", "inherit"] : "inherit",
  });
  return { status: r.status ?? 1, stdout: r.stdout ?? "" };
};

const defaultMakeTempDir = () => realpathSync(mkdtempSync(join(tmpdir(), TEMP_PREFIX)));

/**
 * 要不要改到暫時 worktree 跑：呼叫的目錄就是主 checkout，而且還不是暫時 worktree 裡那一次（沒有 E2E_ENV_DIR）。
 * @param {{ root: string; main: string | null; envDir?: string }} input
 */
export function shouldIsolate({ root, main, envDir }) {
  return !envDir && main !== null && main === root;
}

/**
 * 只刪這個流程自己建的暫時資料夾：名稱開頭要是 TEMP_PREFIX、上一層要是系統暫存資料夾。
 * @param {string} dir
 */
export function isOwnTempDir(dir) {
  return basename(dir).startsWith(TEMP_PREFIX) && dirname(dir) === realpathSync(tmpdir());
}

/**
 * 在暫時 worktree 跑一次 e2e，回結束碼。不論哪一步失敗（或丟例外），都會複製截圖、移除暫時 worktree。
 * @param {{
 *   mainDir: string;
 *   env?: Record<string, string | undefined>;
 *   exec?: (cmd: string, args: string[], opts: { cwd: string; env: Record<string, string | undefined>; capture?: boolean }) => { status: number; stdout: string };
 *   makeTempDir?: () => string;
 *   log?: (line: string) => void;
 * }} input
 * @returns {number}
 */
export function runIsolated({
  mainDir,
  env = process.env,
  exec = defaultExec,
  makeTempDir = defaultMakeTempDir,
  log = (line) => console.log(line),
}) {
  const plainEnv = gitEnv();
  const git = (args, capture = false) =>
    exec("git", args, { cwd: mainDir, env: { ...plainEnv }, capture });

  const head = git(["rev-parse", "HEAD"], true);
  const sha = head.stdout.trim();
  if (head.status !== 0 || !sha) {
    log("[e2e] 中止：讀不到目前的 commit（git rev-parse HEAD）");
    return 1;
  }

  const temp = makeTempDir();
  log(
    `[e2e] 在暫時 worktree 跑：${temp}（commit ${sha.slice(0, 7)}；沒 commit 的改動不算）`,
  );
  let status = 1;
  try {
    if (git(["worktree", "add", "--detach", temp, sha]).status !== 0) {
      log("[e2e] 中止：建立暫時 worktree 失敗");
      return (status = 1);
    }
    // HUSKY=0：不要讓 prepare 去動 git 的 hooks 設定
    const install = exec("pnpm", ["install", "--frozen-lockfile", "--prefer-offline"], {
      cwd: temp,
      env: { ...env, HUSKY: "0" },
    });
    if (install.status !== 0) {
      log("[e2e] 中止：暫時 worktree 裝套件失敗（pnpm install）");
      return (status = 1);
    }
    const run = exec("node", ["scripts/e2e-guest.mjs"], {
      cwd: temp,
      env: {
        ...env,
        E2E_ENV_DIR: mainDir,
        PLAYWRIGHT_BROWSERS_PATH: join(mainDir, BROWSERS_DIR),
      },
    });
    return (status = run.status);
  } catch (e) {
    log(`[e2e] 失敗：${e instanceof Error ? e.message : String(e)}`);
    return (status = 1);
  } finally {
    const removed = cleanup({ mainDir, temp, git, log });
    if (status !== 0 && removed) log("[e2e] 暫時 worktree 已移除（失敗也會移除）");
  }
}

/**
 * 截圖複製回平常目錄、移除暫時 worktree。每一步各自處理錯誤，前一步壞了後面照做。
 * @param {{ mainDir: string; temp: string; git: (args: string[]) => { status: number }; log: (line: string) => void }} input
 * @returns {boolean} 暫時 worktree 是否已經刪掉
 */
function cleanup({ mainDir, temp, git, log }) {
  try {
    const from = join(temp, OUTPUT_DIR);
    if (existsSync(from)) {
      const to = join(mainDir, OUTPUT_DIR);
      rmSync(to, { recursive: true, force: true });
      mkdirSync(dirname(to), { recursive: true });
      cpSync(from, to, { recursive: true });
      log(`[e2e] 截圖：${to}`);
    }
  } catch (e) {
    log(`[e2e] 截圖複製失敗：${e instanceof Error ? e.message : String(e)}`);
  }
  try {
    git(["worktree", "remove", "--force", temp]);
  } catch {
    // 下面 rmSync＋prune 補
  }
  try {
    if (existsSync(temp) && isOwnTempDir(temp))
      rmSync(temp, { recursive: true, force: true, maxRetries: 5, retryDelay: 500 });
  } catch (e) {
    log(`[e2e] 刪暫時 worktree 失敗：${e instanceof Error ? e.message : String(e)}`);
  }
  try {
    git(["worktree", "prune"]);
  } catch {
    // 留給下面的提示
  }
  if (existsSync(temp)) {
    log(
      `[e2e] 暫時 worktree 沒刪乾淨，請手動刪：rm -rf ${temp} && git -C ${mainDir} worktree prune`,
    );
    return false;
  }
  return true;
}
