import { describe, expect, it, vi } from "vitest";
import { cleanupTarget, devTarget } from "./cleanupTarget.mts";

const devUrl = "postgresql://u:p@ep-dev-123.aws.neon.tech/db";
const devFiles = {
  local: { DATABASE_URL: devUrl },
  e2e: { E2E_RESET_DB_HOST: "ep-dev-123.aws.neon.tech" },
};
const prodUrl = "postgresql://secret-user:secret-pass@prod-host.example/db";
const github = {
  GITHUB_ACTIONS: "true",
  GITHUB_REF: "refs/heads/main",
  DATABASE_URL: prodUrl,
};

const reasonOf = (t) => {
  expect(t.ok).toBe(false);
  expect(t.reason).not.toMatch(/secret|prod-host|ep-dev/);
  return t.reason;
};

describe("db:cleanup 連哪個資料庫（#402）：dev", () => {
  const dev = (shell, files = devFiles) => cleanupTarget([], shell, () => files);

  it("DATABASE_URL 的主機等於 E2E_RESET_DB_HOST：放行", () => {
    expect(dev({})).toEqual({ ok: true, mode: "dev", databaseUrl: devUrl });
  });

  it("沒有 DATABASE_URL：中止", () => {
    expect(reasonOf(dev({}, { local: {}, e2e: devFiles.e2e }))).toContain("DATABASE_URL");
  });

  it("沒設 E2E_RESET_DB_HOST：中止", () => {
    expect(reasonOf(dev({}, { local: devFiles.local, e2e: {} }))).toContain(
      "E2E_RESET_DB_HOST",
    );
  });

  it("主機不相符（例如 .env.local 填成正式的）：中止", () => {
    const files = { local: { DATABASE_URL: prodUrl }, e2e: devFiles.e2e };
    expect(reasonOf(dev({}, files))).toContain("不相符");
  });

  it("NODE_ENV=production：中止", () => {
    expect(reasonOf(dev({ NODE_ENV: "production" }))).toContain("production");
  });

  it("在 GitHub Actions 忘了加 --production：沒有 E2E_RESET_DB_HOST，中止", () => {
    expect(reasonOf(dev(github, { local: {}, e2e: {} }))).toContain("E2E_RESET_DB_HOST");
  });

  it("stats:demo 用同一個防呆", () => {
    expect(devTarget({}, devFiles).ok).toBe(true);
    reasonOf(devTarget(github, { local: {}, e2e: {} }));
  });
});

describe("db:cleanup 連哪個資料庫（#402）：--production", () => {
  const prod = (shell) => {
    const readDevFiles = vi.fn(() => devFiles);
    const target = cleanupTarget(["--production"], shell, readDevFiles);
    // 不管過不過，都不讀 .env*
    expect(readDevFiles).not.toHaveBeenCalled();
    return target;
  };

  it("四個條件都有：放行", () => {
    expect(prod(github)).toEqual({
      ok: true,
      mode: "production",
      databaseUrl: prodUrl,
    });
  });

  it("不在 GitHub Actions（例如在本機）：中止", () => {
    expect(reasonOf(prod({ ...github, GITHUB_ACTIONS: undefined }))).toContain(
      "GITHUB_ACTIONS",
    );
  });

  it("不是 main：中止", () => {
    for (const ref of [undefined, "refs/heads/feat/x", "refs/heads/main-2", "main"])
      expect(reasonOf(prod({ ...github, GITHUB_REF: ref }))).toContain("GITHUB_REF");
  });

  it("沒有 DATABASE_URL、空白、格式不對：中止", () => {
    for (const url of [undefined, "", "  ", "not a url"])
      expect(reasonOf(prod({ ...github, DATABASE_URL: url }))).toContain("DATABASE_URL");
  });
});

it("db:cleanup 參數打錯：中止，不當成 dev 也不當成正式", () => {
  for (const args of [["--prod"], ["production"], ["--production", "x"], [""]]) {
    const readDevFiles = vi.fn(() => devFiles);
    expect(reasonOf(cleanupTarget(args, github, readDevFiles))).toContain("參數");
    expect(readDevFiles).not.toHaveBeenCalled();
  }
});
