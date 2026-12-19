// 路人主線實跑（#378）的一行指令：pnpm e2e:guest
// 在主 checkout（平常目錄，3100 有 next dev）呼叫時，自己開暫時 worktree 在那裡跑完再移除（e2e/isolated.mjs）。
// 裝瀏覽器（需要時）→ 防呆 → 確認 3378 沒人用、這個目錄沒有別的 next dev → 重建 dev 資料庫（pnpm db:seed 同一支，#384）→ Playwright（自己起網站在 3378、跑桌面與 375px、跑完關掉）→ 摘要。
// 設定：.env.local 再用 .env.e2e.local 覆蓋（各自先找這個目錄，沒有就找主 checkout，見 e2e/envFiles.mjs）；
// R2 設定一律拿掉、AUDIO_LOCAL_DIR 沒設用 .data/audio（e2e/resetGuard.mjs）。只印檔案路徑，不印任何設定值。
import { spawnSync } from "node:child_process";
import { rmSync } from "node:fs";
import { dirname, isAbsolute, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { mainCheckoutDir, nextDevEnvLeaks, readEnvFiles } from "./e2e/envFiles.mjs";
import { runIsolated, shouldIsolate } from "./e2e/isolated.mjs";
import { DROPPED_KEYS, checkResetTarget, prepareE2eEnv } from "./e2e/resetGuard.mjs";
import { resetDatabase } from "./e2e/resetDb.mjs";
import { busyAddresses, devLockStatus, preflightProblems } from "./e2e/preflight.mjs";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");

// Ctrl-C：子程序（drizzle-kit、seed、Playwright）自己會停，這裡不跟著死，等它收完尾（Playwright 會關掉 next dev）。
// 每一步的結束碼都有檢查，被中斷的那一步不是 0 就會中止；外層等裡面結束才清暫時 worktree
for (const sig of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(sig, () => {});

// 0. 在平常目錄：改到暫時 worktree 跑（E2E_ENV_DIR 有設代表已經是暫時 worktree 裡那一次）
const envDir = process.env.E2E_ENV_DIR;
if (shouldIsolate({ root, main: mainCheckoutDir(root), envDir })) {
  process.exit(runIsolated({ mainDir: root }));
}

// 瀏覽器預設裝在 node_modules 裡（不裝全域）；暫時 worktree 會指到平常目錄的快取。Playwright 的子程序也要帶著
process.env.PLAYWRIGHT_BROWSERS_PATH ||= "0";

const fail = (message) => {
  console.error(`\n[e2e] 中止：${message}\n`);
  process.exit(1);
};

// 1. 瀏覽器：已經裝好就什麼都不做（Playwright 自己會判斷），第一次跑才會下載
const install = spawnSync(
  resolve(root, "node_modules/.bin/playwright"),
  ["install", "--only-shell", "chromium"],
  { cwd: root, stdio: "inherit" },
);
if (install.status !== 0)
  fail(
    process.env.PLAYWRIGHT_BROWSERS_PATH === "0"
      ? "安裝 Chromium 失敗（pnpm e2e:install）"
      : `安裝 Chromium 失敗（裝在 ${process.env.PLAYWRIGHT_BROWSERS_PATH}）`,
  );

// 2. 設定與防呆：只准 dev。之後的子程序（drizzle-kit、seed、Playwright、next dev）都用這一份
// 暫時 worktree 裡：只讀平常目錄的設定（不讀、不複製暫時 worktree 的 .env*）
const files = envDir ? readEnvFiles(envDir, null) : readEnvFiles(root);
console.log(`[e2e] 設定：${files.localPath ?? "（找不到 .env.local）"}`);
console.log(`[e2e] 覆蓋：${files.e2ePath ?? "（找不到 .env.e2e.local）"}`);
const env = prepareE2eEnv({ shell: process.env, local: files.local, e2e: files.e2e });
for (const k of Object.keys(process.env)) if (!(k in env)) delete process.env[k];
Object.assign(process.env, env);
const target = checkResetTarget(process.env);
if (!target.ok) fail(target.reason);
// next dev 會自己讀這個目錄的 .env*，把拿掉的 R2 設定補回去：這個目錄自己的檔不能有
const leaks = nextDevEnvLeaks(root, DROPPED_KEYS);
if (leaks.length > 0)
  fail(
    `這個目錄（${root}）自己的 ${leaks.map((l) => `${l.file}（${l.keys.join("、")}）`).join("、")} 有 R2 設定，` +
      "next dev 會把它讀回網站、錄音會去找 R2。請改在沒有自己 .env.local 的 worktree 跑（設定會從主 checkout 讀），或把那幾行註解掉",
  );

// 3. 網站起得來嗎：起不來就不要先把資料庫砍掉（port 要跟 e2e/playwright.config.ts 一樣）
const PORT = 3378;
const problems = preflightProblems({
  port: PORT,
  root,
  busyOn: await busyAddresses(PORT),
  lock: await devLockStatus(root),
});
if (problems.length > 0) fail(problems.join("\n[e2e] 中止："));

// 4. 重建資料庫（dev 種子資料，#384）。錄音放平常目錄（相對路徑以它為準），3378 的網站也讀同一個絕對路徑
const mainDir = envDir ?? mainCheckoutDir(root) ?? root;
const audioDir = isAbsolute(target.audioDir)
  ? target.audioDir
  : resolve(mainDir, target.audioDir);
process.env.AUDIO_LOCAL_DIR = audioDir;
try {
  await resetDatabase({ root, databaseUrl: target.databaseUrl, audioDir });
} catch (e) {
  fail(`重建資料庫失敗：${e instanceof Error ? e.message : String(e)}`);
}

// 5. 跑主線：截圖資料夾每次先清掉，只留這一次的
rmSync(resolve(root, "e2e/.output"), { recursive: true, force: true });
const r = spawnSync(
  resolve(root, "node_modules/.bin/playwright"),
  ["test", "-c", "e2e/playwright.config.ts"],
  {
    cwd: root,
    stdio: "inherit",
    env: { ...process.env, DATABASE_URL: target.databaseUrl },
  },
);
process.exit(r.status ?? 1);
