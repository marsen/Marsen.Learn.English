import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { expect, it } from "vitest";

const root = fileURLToPath(new URL("../..", import.meta.url));

/** 用很乾淨的環境跑清理腳本（部署時的樣子），防呆會擋下來，不連線 */
const run = (env) =>
  spawnSync(
    process.execPath,
    ["--import", "tsx", "scripts/db-cleanup.mts", "--production"],
    {
      cwd: root,
      encoding: "utf8",
      env: { PATH: process.env.PATH, ...env },
    },
  );

it("db:cleanup 不用其他環境變數就載入得了，沒有 DATABASE_URL 就報錯停止（#402）", () => {
  // 防呆在載入全部模組之後才跑：看到防呆的訊息，表示沒有因為缺 AUTH_SECRET 等變數而失敗
  const r = run({ GITHUB_ACTIONS: "true", GITHUB_REF: "refs/heads/main" });
  expect(r.stderr).toContain("DATABASE_URL 沒設定");
  expect(r.stderr).not.toContain("[env]");
  expect(r.stdout).not.toContain("設定：");
  expect(r.status).toBe(1);
}, 60_000);
