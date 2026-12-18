import { spawnSync } from "node:child_process";
import { mkdtempSync, realpathSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import {
  E2E_FILE,
  LOCAL_FILE,
  findFirst,
  mainCheckoutDir,
  nextDevEnvLeaks,
  readEnvFiles,
} from "./envFiles.mjs";

// 測試只碰暫存資料夾：主 checkout 一律明確傳進去，不讓它找到真的 repo 的設定檔
const tempDir = () => realpathSync(mkdtempSync(join(tmpdir(), "e2e-env-")));

/** 在暫存資料夾跑 git，不帶外面的 GIT_* 變數（git hook 裡跑測試時會有） */
const git = (cwd, ...args) => {
  const env = { ...process.env };
  for (const k of Object.keys(env)) if (k.startsWith("GIT_")) delete env[k];
  const r = spawnSync("git", args, { cwd, env, encoding: "utf8" });
  if (r.status !== 0) throw new Error(`git ${args.join(" ")} 失敗`);
};

describe("找設定檔（#378）", () => {
  it("執行的目錄有就用它，沒有才用主 checkout 的", () => {
    const exists = (p) => p === "/main/.env.local" || p === "/wt/.env.e2e.local";
    expect(findFirst(LOCAL_FILE, ["/wt", "/main"], exists)).toBe("/main/.env.local");
    expect(findFirst(E2E_FILE, ["/wt", "/main"], exists)).toBe("/wt/.env.e2e.local");
  });

  it("都沒有：回 null；略過 null 的目錄", () => {
    expect(findFirst(LOCAL_FILE, [null, "/wt"], () => false)).toBeNull();
  });

  it("在 worktree 裡找得到主 checkout；在主 checkout 裡就是自己；不是 git 目錄回 null", () => {
    const main = tempDir();
    git(main, "init", "-q");
    git(
      main,
      "-c",
      "user.name=t",
      "-c",
      "user.email=t@t",
      "-c",
      "commit.gpgsign=false",
      "-c",
      "core.hooksPath=/dev/null",
      "commit",
      "-q",
      "--allow-empty",
      "-m",
      "init",
    );
    const wt = join(tempDir(), "wt");
    git(main, "worktree", "add", "-q", "--detach", wt);
    expect(mainCheckoutDir(wt)).toBe(main);
    expect(mainCheckoutDir(main)).toBe(main);
    expect(mainCheckoutDir(tempDir())).toBeNull();
  });

  it("root 沒有的檔改讀主 checkout 的；兩個檔都解析成物件", () => {
    const main = tempDir();
    const root = tempDir();
    writeFileSync(join(main, LOCAL_FILE), "A=1\nB=from-local\n");
    writeFileSync(join(root, E2E_FILE), "B=from-e2e\n");
    const r = readEnvFiles(root, main);
    expect(r.localPath).toBe(join(main, LOCAL_FILE));
    expect(r.e2ePath).toBe(join(root, E2E_FILE));
    expect(r.local.A).toBe("1");
    expect(r.local.B).toBe("from-local");
    expect(r.e2e.B).toBe("from-e2e");
  });

  it("root 和主 checkout 都有：用 root 的", () => {
    const main = tempDir();
    const root = tempDir();
    writeFileSync(join(main, LOCAL_FILE), "A=main\n");
    writeFileSync(join(root, LOCAL_FILE), "A=root\n");
    expect(readEnvFiles(root, main).local.A).toBe("root");
  });

  it("檔案都不存在：空物件、路徑 null", () => {
    const r = readEnvFiles(tempDir(), null);
    expect(r.localPath).toBeNull();
    expect(r.e2ePath).toBeNull();
    expect(Object.keys(r.local)).toHaveLength(0);
    expect(Object.keys(r.e2e)).toHaveLength(0);
  });

  it("執行目錄自己的 .env* 有 R2 的 key：列出檔名和 key（不含值），註解掉的不算", () => {
    const root = tempDir();
    writeFileSync(
      join(root, LOCAL_FILE),
      "A=1\nR2_BUCKET=secret-value\n# R2_ACCOUNT_ID=x\n",
    );
    writeFileSync(join(root, ".env"), "AUDIO_CDN_BASE=https://x\n");
    const leaks = nextDevEnvLeaks(root, ["R2_BUCKET", "R2_ACCOUNT_ID", "AUDIO_CDN_BASE"]);
    expect(leaks).toEqual([
      { file: ".env.local", keys: ["R2_BUCKET"] },
      { file: ".env", keys: ["AUDIO_CDN_BASE"] },
    ]);
    expect(JSON.stringify(leaks)).not.toContain("secret-value");
  });

  it("沒有 .env* 或沒有那些 key：空陣列", () => {
    const root = tempDir();
    expect(nextDevEnvLeaks(root, ["R2_BUCKET"])).toEqual([]);
    writeFileSync(join(root, ".env.development"), "A=1\n");
    expect(nextDevEnvLeaks(root, ["R2_BUCKET"])).toEqual([]);
  });
});
