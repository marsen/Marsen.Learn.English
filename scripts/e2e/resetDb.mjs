// 路人主線實跑（#378）：把 dev 資料庫砍光重建成 dev 種子資料（#384，跟 pnpm db:seed 同一支 scripts/db-seed.mts）。
// 只由 scripts/e2e-guest.mjs 在防呆（resetGuard.mjs）放行後呼叫；種子程式自己會再檢查一次（同一個 checkResetTarget）。
import { spawnSync } from "node:child_process";
import { resolve } from "node:path";

/** 公開考卷（e2e/guest.spec.ts 也用這個編號；種子程式的 SEED_PUBLIC_SET_ID） */
export const SEED_SET_ID = "s1-sample-0001";

/**
 * 跑種子程式：設定沿用呼叫端整理好的 process.env，連線字串和錄音的絕對路徑明確帶入。
 * @param {{ root: string; databaseUrl: string; audioDir: string }} opts
 */
export async function resetDatabase({ root, databaseUrl, audioDir }) {
  const r = spawnSync(
    resolve(root, "node_modules/.bin/tsx"),
    [resolve(root, "scripts/db-seed.mts")],
    {
      cwd: root,
      stdio: "inherit",
      env: { ...process.env, DATABASE_URL: databaseUrl, AUDIO_LOCAL_DIR: audioDir },
    },
  );
  if (r.status !== 0) throw new Error(`種子程式失敗（結束碼 ${r.status}）`);
}
