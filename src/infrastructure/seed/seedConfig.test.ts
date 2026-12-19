import { describe, expect, it } from "vitest";
import { seedConfigFrom } from "./seedConfig";

const MAIN = "/repo/main";
const base = { SEED_OWNER_EMAIL: "Owner@Example.com ", AUDIO_LOCAL_DIR: ".data/audio" };

describe("seedConfigFrom：種子資料的設定", () => {
  it("SEED_OWNER_EMAIL 沒設就中止，不給預設值", () => {
    const r = seedConfigFrom({ ...base, SEED_OWNER_EMAIL: undefined }, MAIN);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.reason).toContain("SEED_OWNER_EMAIL");
    expect(seedConfigFrom({ ...base, SEED_OWNER_EMAIL: "  " }, MAIN).ok).toBe(false);
  });

  it("email 正規化（去空白、小寫）", () => {
    const r = seedConfigFrom(base, MAIN);
    if (!r.ok) throw new Error(r.reason);
    expect(r.config.ownerEmail).toBe("owner@example.com");
  });

  it("SEED_QG_RESULTS 沒設：用主 checkout 的 generator/results", () => {
    const r = seedConfigFrom(base, MAIN);
    if (!r.ok) throw new Error(r.reason);
    expect(r.config.resultsDir).toBe("/repo/main/generator/results");
  });

  it("SEED_QG_RESULTS 有設：絕對路徑照用，相對路徑以主 checkout 為準", () => {
    const abs = seedConfigFrom({ ...base, SEED_QG_RESULTS: "/data/results" }, MAIN);
    const rel = seedConfigFrom({ ...base, SEED_QG_RESULTS: "../qg/results" }, MAIN);
    if (!abs.ok || !rel.ok) throw new Error("設定應該通過");
    expect(abs.config.resultsDir).toBe("/data/results");
    expect(rel.config.resultsDir).toBe("/repo/qg/results");
  });

  it("錄音路徑：相對的以主 checkout 解析成絕對路徑，絕對的照用", () => {
    const rel = seedConfigFrom(base, MAIN);
    const abs = seedConfigFrom({ ...base, AUDIO_LOCAL_DIR: "/tmp/audio" }, MAIN);
    if (!rel.ok || !abs.ok) throw new Error("設定應該通過");
    expect(rel.config.audioDir).toBe("/repo/main/.data/audio");
    expect(abs.config.audioDir).toBe("/tmp/audio");
  });

  it("AUDIO_LOCAL_DIR 沒設就中止", () => {
    expect(seedConfigFrom({ ...base, AUDIO_LOCAL_DIR: undefined }, MAIN).ok).toBe(false);
  });
});
