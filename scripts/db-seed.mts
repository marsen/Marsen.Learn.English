// dev 種子資料（#384）：pnpm db:seed。把 dev 資料庫清空重建成一套日常可用的資料（e2e 也用這一支，scripts/e2e/resetDb.mjs）。
// 設定：.env.local 再用 .env.e2e.local 覆蓋（先找這個目錄，沒有再找平常目錄）；R2 設定一律拿掉，錄音放本機（#378 的 prepareE2eEnv）。
// 防呆順序：讀設定 → 只准 dev（checkResetTarget）→ 找到考卷、合格的夠份數 → 才清空、migration、寫入（src/infrastructure/seed/runSeed.ts）。
// 只印檔案路徑和種子帳號，不印任何設定值。
import { spawnSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { mainCheckoutDir, readEnvFiles } from "./e2e/envFiles.mjs";
import { checkResetTarget, prepareE2eEnv } from "./e2e/resetGuard.mjs";
import { runSeed } from "@/infrastructure/seed/runSeed";
import { loadCandidates, readExamFiles } from "@/infrastructure/seed/seedSource";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const SAMPLE_SET_JSON = "tests/fixtures/set.sample.json";
const SAMPLE_AUDIO = "public/landing-demo/audio.mp3";

const fail = (message: string): never => {
  console.error(`\n[seed] 中止：${message}\n`);
  process.exit(1);
};

// 平常目錄：e2e 的暫時 worktree 會用 E2E_ENV_DIR 指回來；相對路徑（錄音、考卷來源）都以它為準
const envDir = process.env.E2E_ENV_DIR;
const mainDir = envDir ?? mainCheckoutDir(root) ?? root;
const files = envDir ? readEnvFiles(envDir, null) : readEnvFiles(root);
console.log(`[seed] 設定：${files.localPath ?? "（找不到 .env.local）"}`);
console.log(`[seed] 覆蓋：${files.e2ePath ?? "（找不到 .env.e2e.local）"}`);
const env = prepareE2eEnv({ shell: process.env, local: files.local, e2e: files.e2e });
for (const k of Object.keys(process.env)) if (!(k in env)) delete process.env[k];
Object.assign(process.env, env);

let databaseUrl = "";
const result = await runSeed(process.env, mainDir, {
  checkTarget: () => {
    const t = checkResetTarget(process.env);
    if (t.ok) databaseUrl = t.databaseUrl;
    return t.ok ? { ok: true } : t;
  },
  loadCandidates,
  log: (line) => console.log(`[seed] ${line}`),

  async reset() {
    const { neon } = await import("@neondatabase/serverless");
    const sql = neon(databaseUrl);
    console.log("[seed] 清空資料庫（drop schema）…");
    await sql`DROP SCHEMA IF EXISTS drizzle CASCADE`;
    await sql`DROP SCHEMA IF EXISTS public CASCADE`;
    await sql`CREATE SCHEMA public`;
    console.log("[seed] 跑 migration…");
    // 連線字串明確帶入（drizzle.config.ts 的 dotenv 不會覆蓋已經有的變數）
    const r = spawnSync(resolve(root, "node_modules/.bin/drizzle-kit"), ["migrate"], {
      cwd: root,
      stdio: "inherit",
      env: { ...process.env, DATABASE_URL: databaseUrl },
    });
    if (r.status !== 0) throw new Error(`drizzle-kit migrate 失敗（結束碼 ${r.status}）`);
  },

  async seed(config, plan) {
    // 網站的程式（env.ts）在載入時檢查環境變數：設定整理好之後才載入
    process.env.AUDIO_LOCAL_DIR = config.audioDir;
    const [{ neon }, { drizzle }, schema, repos, storage, crypto, { seedDatabase }] =
      await Promise.all([
        import("@neondatabase/serverless"),
        import("drizzle-orm/neon-http"),
        import("@/infrastructure/db/schema"),
        Promise.all([
          import("@/infrastructure/persistence/drizzleAccountRepository"),
          import("@/infrastructure/persistence/drizzleExamSetRepository"),
          import("@/infrastructure/persistence/drizzleAttemptRepository"),
          import("@/infrastructure/persistence/drizzleHoldingRepository"),
        ]),
        import("@/infrastructure/storage/localAudioStorage"),
        import("@/infrastructure/crypto/nodeSha256"),
        import("@/infrastructure/seed/seedDatabase"),
      ]);
    const db = drizzle(neon(databaseUrl), { schema });
    const [acc, sets, att, hold] = repos;
    console.log(`[seed] 寫入帳號、考卷（錄音放 ${config.audioDir}）…`);
    return seedDatabase(
      {
        accounts: new acc.DrizzleAccountRepository(db),
        sets: new sets.DrizzleExamSetRepository(db),
        attempts: new att.DrizzleAttemptRepository(db),
        holdings: new hold.DrizzleHoldingRepository(db),
        // 直接用本機資料夾，不走 DI（絕不碰 R2）
        storage: new storage.LocalAudioStorage(config.audioDir),
        sha256: new crypto.NodeSha256(),
      },
      {
        ownerEmail: config.ownerEmail,
        picks: plan.picks,
        studentHolds: plan.studentHolds,
        readPick: (p) => readExamFiles(p.dir),
        sample: {
          setJsonText: await readFile(resolve(root, SAMPLE_SET_JSON), "utf8"),
          audio: new Uint8Array(await readFile(resolve(root, SAMPLE_AUDIO))),
        },
      },
    );
  },
}).catch((e: unknown) => fail(`重建失敗：${e instanceof Error ? e.message : String(e)}`));

if (!result.ok) fail(result.reason);
else {
  const { summary, config } = result;
  console.log("\n[seed] 完成。考卷：");
  for (const s of summary.sets)
    console.log(`  ${s.setId}  ${s.title}  ${s.status}  ${s.access}`);
  console.log(`[seed] 測試學生已擁有：${summary.studentHolds.join("、")}`);
  console.log(
    "[seed] 帳號（到 /login 輸入 email；沒設 RESEND_API_KEY 時登入碼直接顯示在登入頁）：",
  );
  for (const a of summary.accounts) {
    const label =
      a.email === config.ownerEmail ? "SEED_OWNER_EMAIL 設定的 email" : a.email;
    console.log(`  ${label}（${a.roles.join("、")}）`);
  }
  console.log(`[seed] 錄音：${config.audioDir}`);
}
