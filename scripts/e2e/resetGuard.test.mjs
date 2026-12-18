import { describe, expect, it } from "vitest";
import { checkResetTarget } from "./resetGuard.mjs";

const devUrl =
  "postgresql://u:p@ep-dev-123.ap-southeast-1.aws.neon.tech/db?sslmode=require";
const devEnv = {
  DATABASE_URL: devUrl,
  E2E_RESET_DB_HOST: "ep-dev-123.ap-southeast-1.aws.neon.tech",
  AUDIO_LOCAL_DIR: ".data/audio",
};

const reasonOf = (env) => {
  const r = checkResetTarget(env);
  expect(r.ok).toBe(false);
  return r.ok ? "" : r.reason;
};

describe("重建資料庫前的防呆（#378）", () => {
  it("主機名稱跟允許的完全相同、沒有正式環境的設定：放行，回傳檢查過的連線與錄音資料夾", () => {
    expect(checkResetTarget(devEnv)).toEqual({
      ok: true,
      databaseUrl: devUrl,
      audioDir: ".data/audio",
    });
  });

  it("允許的主機名稱前後空白、大小寫不同也算相同", () => {
    const r = checkResetTarget({
      ...devEnv,
      E2E_RESET_DB_HOST: "  EP-DEV-123.ap-southeast-1.aws.neon.tech ",
    });
    expect(r.ok).toBe(true);
  });

  it("沒有 DATABASE_URL（例如沒有 .env.local）：中止", () => {
    expect(reasonOf({ ...devEnv, DATABASE_URL: undefined })).toContain("DATABASE_URL");
  });

  it("沒設 E2E_RESET_DB_HOST：中止（沒有人確認過就不清資料庫）", () => {
    expect(reasonOf({ ...devEnv, E2E_RESET_DB_HOST: "" })).toContain("E2E_RESET_DB_HOST");
  });

  it("DATABASE_URL 解析不了：中止", () => {
    expect(reasonOf({ ...devEnv, DATABASE_URL: "not a url" })).toContain("格式");
  });

  it("主機名稱不相符（例如換成正式環境的連線）：中止", () => {
    expect(
      reasonOf({
        ...devEnv,
        DATABASE_URL: "postgresql://u:p@ep-main-999.ap-southeast-1.aws.neon.tech/db",
      }),
    ).toContain("不相符");
  });

  it("只是名稱包含允許的主機名稱也不放行（要完全相同）", () => {
    expect(
      reasonOf({
        ...devEnv,
        DATABASE_URL:
          "postgresql://u:p@ep-dev-123.ap-southeast-1.aws.neon.tech.evil.example/db",
      }),
    ).toContain("不相符");
  });

  it("訊息不帶連線字串、主機名稱", () => {
    const reason = reasonOf({
      ...devEnv,
      DATABASE_URL: "postgresql://secret-user:secret-pass@prod-host.example/db",
    });
    expect(reason).not.toContain("secret");
    expect(reason).not.toContain("prod-host");
    expect(reason).not.toContain("ep-dev-123");
  });

  it("NODE_ENV=production：中止", () => {
    expect(reasonOf({ ...devEnv, NODE_ENV: "production" })).toContain("production");
  });

  it("有任一個 R2 設定：中止", () => {
    expect(reasonOf({ ...devEnv, R2_BUCKET: "learn-english-audio" })).toContain(
      "R2_BUCKET",
    );
  });

  it("沒設 AUDIO_LOCAL_DIR：中止", () => {
    expect(reasonOf({ ...devEnv, AUDIO_LOCAL_DIR: undefined })).toContain(
      "AUDIO_LOCAL_DIR",
    );
  });
});
