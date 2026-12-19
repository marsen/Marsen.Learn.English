import { spawnSync } from "node:child_process";
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  realpathSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import {
  BROWSERS_DIR,
  OUTPUT_DIR,
  TEMP_PREFIX,
  isOwnTempDir,
  runIsolated,
  shouldIsolate,
} from "./isolated.mjs";

// 只碰系統暫存資料夾；pnpm install、e2e 本身一律換成假的，不連資料庫、不起網站
// 測試建的暫存資料夾都記下來，每個測試完刪掉（不留垃圾，也不跟真的殘留 worktree 混在一起）
const created = [];
const tempDir = (prefix = "e2e-iso-") => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), prefix)));
  created.push(dir);
  return dir;
};
afterEach(() => {
  for (const dir of created.splice(0)) rmSync(dir, { recursive: true, force: true });
});

const cleanGitEnv = () => {
  const env = { ...process.env };
  for (const k of Object.keys(env)) if (k.startsWith("GIT_")) delete env[k];
  return env;
};
const git = (cwd, ...args) => {
  const r = spawnSync("git", args, { cwd, env: cleanGitEnv(), encoding: "utf8" });
  if (r.status !== 0) throw new Error(`git ${args.join(" ")} 失敗：${r.stderr}`);
  return r.stdout;
};

/** 真的 git repo（一個 commit），當作平常目錄 */
const makeRepo = () => {
  const main = tempDir();
  git(main, "init", "-q");
  writeFileSync(join(main, "a.txt"), "a\n");
  writeFileSync(join(main, ".gitignore"), "/e2e/.output/\n");
  git(main, "add", ".");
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
    "-m",
    "init",
  );
  return main;
};

const worktreeCount = (main) =>
  git(main, "worktree", "list", "--porcelain")
    .split("\n")
    .filter((l) => l.startsWith("worktree ")).length;

/**
 * git 用真的，pnpm／node 換成假的。
 * @param {{ install?: number; run?: number; throwOn?: string; onRun?: (cwd: string, env: Record<string, string | undefined>) => void }} [fake]
 */
const fakeExec = (fake = {}) => {
  const calls = [];
  const exec = (cmd, args, opts) => {
    calls.push({ cmd, args, cwd: opts.cwd, env: opts.env });
    if (cmd === "git") {
      const r = spawnSync("git", args, {
        cwd: opts.cwd,
        env: opts.env,
        encoding: "utf8",
      });
      return { status: r.status ?? 1, stdout: r.stdout ?? "" };
    }
    if (fake.throwOn === cmd) throw new Error("爆了");
    if (cmd === "pnpm") return { status: fake.install ?? 0, stdout: "" };
    fake.onRun?.(opts.cwd, opts.env);
    return { status: fake.run ?? 0, stdout: "" };
  };
  return { exec, calls };
};

const quiet = () => {};

describe("要不要開暫時 worktree（#378）", () => {
  it("在主 checkout 呼叫：要", () => {
    expect(shouldIsolate({ root: "/main", main: "/main" })).toBe(true);
  });
  it("在別的 worktree 呼叫：不要，就地跑", () => {
    expect(shouldIsolate({ root: "/wt", main: "/main" })).toBe(false);
  });
  it("已經是暫時 worktree 裡那一次（有 E2E_ENV_DIR）：不要，不會遞迴", () => {
    expect(shouldIsolate({ root: "/main", main: "/main", envDir: "/main" })).toBe(false);
  });
  it("不是 git 目錄：不要", () => {
    expect(shouldIsolate({ root: "/x", main: null })).toBe(false);
  });
});

describe("暫時 worktree（#378）", () => {
  it("成功：建 detached worktree（HEAD）→ 裝套件 → 跑 → 截圖複製回平常目錄 → 移除 worktree，平常目錄 git status 乾淨", () => {
    const main = makeRepo();
    const head = git(main, "rev-parse", "HEAD").trim();
    let seen;
    const { exec, calls } = fakeExec({
      onRun: (cwd, env) => {
        seen = {
          cwd,
          head: git(cwd, "rev-parse", "HEAD").trim(),
          detached: spawnSync("git", ["symbolic-ref", "-q", "HEAD"], {
            cwd,
            env: cleanGitEnv(),
          }).status,
          worktrees: worktreeCount(main),
          envDir: env.E2E_ENV_DIR,
          browsers: env.PLAYWRIGHT_BROWSERS_PATH,
          hasEnvLocal: existsSync(join(cwd, ".env.local")),
        };
        mkdirSync(join(cwd, OUTPUT_DIR, "desktop"), { recursive: true });
        writeFileSync(join(cwd, OUTPUT_DIR, "desktop", "01.png"), "png");
      },
    });

    const code = runIsolated({ mainDir: main, env: {}, exec, log: quiet });

    expect(code).toBe(0);
    expect(seen.cwd).not.toBe(main);
    expect(isOwnTempDir(seen.cwd)).toBe(true);
    expect(seen.head).toBe(head);
    expect(seen.detached).not.toBe(0);
    expect(seen.worktrees).toBe(2);
    expect(seen.envDir).toBe(main);
    expect(seen.browsers).toBe(join(main, BROWSERS_DIR));
    expect(seen.hasEnvLocal).toBe(false);
    expect(calls.map((c) => c.cmd).filter((c) => c !== "git")).toEqual(["pnpm", "node"]);
    expect(calls.find((c) => c.cmd === "pnpm").env.HUSKY).toBe("0");
    expect(existsSync(join(main, OUTPUT_DIR, "desktop", "01.png"))).toBe(true);
    expect(existsSync(seen.cwd)).toBe(false);
    expect(worktreeCount(main)).toBe(1);
    expect(git(main, "status", "--porcelain")).toBe("");
  });

  it("e2e 失敗：回失敗的結束碼，worktree 照樣移除、截圖照樣複製", () => {
    const main = makeRepo();
    let temp;
    const { exec } = fakeExec({
      run: 1,
      onRun: (cwd) => {
        temp = cwd;
        mkdirSync(join(cwd, OUTPUT_DIR, "test-results"), { recursive: true });
        writeFileSync(join(cwd, OUTPUT_DIR, "test-results", "fail.png"), "png");
      },
    });
    expect(runIsolated({ mainDir: main, env: {}, exec, log: quiet })).toBe(1);
    expect(existsSync(temp)).toBe(false);
    expect(worktreeCount(main)).toBe(1);
    expect(existsSync(join(main, OUTPUT_DIR, "test-results", "fail.png"))).toBe(true);
    expect(git(main, "status", "--porcelain")).toBe("");
  });

  it("裝套件失敗：不跑 e2e，worktree 移除", () => {
    const main = makeRepo();
    const { exec, calls } = fakeExec({ install: 1 });
    expect(runIsolated({ mainDir: main, env: {}, exec, log: quiet })).toBe(1);
    expect(calls.some((c) => c.cmd === "node")).toBe(false);
    const temp = calls.find((c) => c.cmd === "pnpm").cwd;
    expect(existsSync(temp)).toBe(false);
    expect(worktreeCount(main)).toBe(1);
  });

  it("中途丟例外：回 1，worktree 照樣移除", () => {
    const main = makeRepo();
    const { exec, calls } = fakeExec({ throwOn: "node" });
    expect(runIsolated({ mainDir: main, env: {}, exec, log: quiet })).toBe(1);
    const temp = calls.find((c) => c.cmd === "pnpm").cwd;
    expect(existsSync(temp)).toBe(false);
    expect(worktreeCount(main)).toBe(1);
    expect(git(main, "status", "--porcelain")).toBe("");
  });

  it("沒有新截圖：不動平常目錄的 e2e/.output", () => {
    const main = makeRepo();
    mkdirSync(join(main, OUTPUT_DIR), { recursive: true });
    writeFileSync(join(main, OUTPUT_DIR, "old.png"), "old");
    const { exec } = fakeExec({ install: 1 });
    runIsolated({ mainDir: main, env: {}, exec, log: quiet });
    expect(existsSync(join(main, OUTPUT_DIR, "old.png"))).toBe(true);
  });

  it("讀不到 HEAD：不建 worktree，回 1", () => {
    const main = tempDir();
    git(main, "init", "-q");
    const { exec, calls } = fakeExec();
    let made = false;
    const code = runIsolated({
      mainDir: main,
      env: {},
      exec,
      makeTempDir: () => ((made = true), tempDir(TEMP_PREFIX)),
      log: quiet,
    });
    expect(code).toBe(1);
    expect(made).toBe(false);
    expect(calls.some((c) => c.args.includes("worktree"))).toBe(false);
  });

  it("只認自己建的暫時資料夾", () => {
    expect(isOwnTempDir(tempDir(TEMP_PREFIX))).toBe(true);
    expect(isOwnTempDir(tempDir("other-"))).toBe(false);
    expect(isOwnTempDir(join("/Users/x", `${TEMP_PREFIX}abc`))).toBe(false);
  });
});
