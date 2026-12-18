import { describe, expect, it } from "vitest";
import { checkResetTarget, prepareE2eEnv } from "./resetGuard.mjs";

const devUrl =
  "postgresql://u:p@ep-dev-123.ap-southeast-1.aws.neon.tech/db?sslmode=require";
const devHost = "ep-dev-123.ap-southeast-1.aws.neon.tech";
const devEnv = {
  DATABASE_URL: devUrl,
  E2E_RESET_DB_HOST: devHost,
  AUDIO_LOCAL_DIR: ".data/audio",
};

const reasonOf = (env) => {
  const r = checkResetTarget(env);
  expect(r.ok).toBe(false);
  return r.ok ? "" : r.reason;
};

describe("組出這次要用的設定（#378）", () => {
  const local = {
    DATABASE_URL: devUrl,
    AUDIO_LOCAL_DIR: "media",
    R2_ACCOUNT_ID: "a",
    R2_ACCESS_KEY_ID: "b",
    R2_SECRET_ACCESS_KEY: "c",
    R2_BUCKET: "d",
    AUDIO_CDN_BASE: "https://audio.example",
    AUDIO_PASS_SECRET: "s",
  };

  it(".env.e2e.local 覆蓋 .env.local，.env.local 覆蓋 shell", () => {
    const env = prepareE2eEnv({
      shell: { PATH: "/bin", DATABASE_URL: "postgresql://u:p@shell-host/db" },
      local,
      e2e: { E2E_RESET_DB_HOST: devHost, AUDIO_LOCAL_DIR: "e2e-audio" },
    });
    expect(env.PATH).toBe("/bin");
    expect(env.DATABASE_URL).toBe(devUrl);
    expect(env.E2E_RESET_DB_HOST).toBe(devHost);
    expect(env.AUDIO_LOCAL_DIR).toBe("e2e-audio");
  });

  it("R2 與 AUDIO_CDN_BASE、AUDIO_PASS_SECRET 一律拿掉（不管從哪裡來）", () => {
    const env = prepareE2eEnv({
      shell: { R2_BUCKET: "from-shell" },
      local,
      e2e: { R2_ACCOUNT_ID: "from-e2e" },
    });
    for (const k of [
      "R2_ACCOUNT_ID",
      "R2_ACCESS_KEY_ID",
      "R2_SECRET_ACCESS_KEY",
      "R2_BUCKET",
      "AUDIO_CDN_BASE",
      "AUDIO_PASS_SECRET",
    ])
      expect(env).not.toHaveProperty(k);
  });

  it("AUDIO_LOCAL_DIR 有設就照用", () => {
    expect(prepareE2eEnv({ shell: {}, local, e2e: {} }).AUDIO_LOCAL_DIR).toBe("media");
  });

  it("AUDIO_LOCAL_DIR 沒設或空白：用 .data/audio", () => {
    expect(prepareE2eEnv({ shell: {}, local: {}, e2e: {} }).AUDIO_LOCAL_DIR).toBe(
      ".data/audio",
    );
    expect(
      prepareE2eEnv({ shell: {}, local: { AUDIO_LOCAL_DIR: " " }, e2e: {} })
        .AUDIO_LOCAL_DIR,
    ).toBe(".data/audio");
  });

  it("讓 next dev 不再自己讀 .env*（設 __NEXT_PROCESSED_ENV）", () => {
    expect(prepareE2eEnv({ shell: {}, local: {}, e2e: {} }).__NEXT_PROCESSED_ENV).toBe(
      "true",
    );
  });

  it("只有 .env.local 加一行 E2E_RESET_DB_HOST 的 .env.e2e.local：放行", () => {
    const env = prepareE2eEnv({
      shell: {},
      local,
      e2e: { E2E_RESET_DB_HOST: devHost },
    });
    expect(checkResetTarget(env)).toEqual({
      ok: true,
      databaseUrl: devUrl,
      audioDir: "media",
    });
  });

  it("沒有 .env.e2e.local：中止，訊息提到要建它", () => {
    const env = prepareE2eEnv({ shell: {}, local, e2e: {} });
    expect(reasonOf(env)).toContain(".env.e2e.local");
  });
});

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

  it("沒有 DATABASE_URL（例如找不到 .env.local）：中止", () => {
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

  it("沒經過整理、還有 R2 設定：中止", () => {
    expect(reasonOf({ ...devEnv, R2_BUCKET: "learn-english-audio" })).toContain(
      "R2_BUCKET",
    );
  });

  it("沒經過整理、沒設 AUDIO_LOCAL_DIR：中止", () => {
    expect(reasonOf({ ...devEnv, AUDIO_LOCAL_DIR: undefined })).toContain(
      "AUDIO_LOCAL_DIR",
    );
  });
});
