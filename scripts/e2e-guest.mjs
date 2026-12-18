// 路人主線實跑（#378）的一行指令：pnpm e2e:guest
// 裝瀏覽器（需要時）→ 防呆 → 確認 3378 沒人用、這個目錄沒有別的 next dev → 重建 dev 資料庫＋seed → Playwright（自己起網站在 3378、跑桌面與 375px、跑完關掉）→ 摘要。
// 設定由 package.json 的 node --env-file-if-exists=.env.local 讀進來；這裡不印任何設定值。
import { spawnSync } from "node:child_process";
import { rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { checkResetTarget } from "./e2e/resetGuard.mjs";
import { resetDatabase } from "./e2e/resetDb.mjs";
import { busyAddresses, devLockStatus, preflightProblems } from "./e2e/preflight.mjs";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
// 瀏覽器裝在 node_modules 裡（不裝全域）；Playwright 的子程序也要帶著
process.env.PLAYWRIGHT_BROWSERS_PATH = "0";

const fail = (message) => {
  console.error(`\n[e2e] 中止：${message}\n`);
  process.exit(1);
};

// 1. 瀏覽器：已經裝好就什麼都不做（Playwright 自己會判斷），第一次跑才會下載
const install = spawnSync("pnpm", ["--silent", "e2e:install"], {
  cwd: root,
  stdio: "inherit",
});
if (install.status !== 0) fail("安裝 Chromium 失敗（pnpm e2e:install）");

// 2. 防呆：只准 dev
const target = checkResetTarget(process.env);
if (!target.ok) fail(target.reason);

// 3. 網站起得來嗎：起不來就不要先把資料庫砍掉（port 要跟 e2e/playwright.config.ts 一樣）
const PORT = 3378;
const problems = preflightProblems({
  port: PORT,
  root,
  busyOn: await busyAddresses(PORT),
  lock: await devLockStatus(root),
});
if (problems.length > 0) fail(problems.join("\n[e2e] 中止："));

// 4. 重建資料庫
try {
  await resetDatabase({
    root,
    databaseUrl: target.databaseUrl,
    audioDir: target.audioDir,
  });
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
