import { rmSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import { fakeTests, makeFakeResults } from "./fakeExamResults";
import { runSeed, type SeedSteps } from "./runSeed";
import { loadCandidates } from "./seedSource";

const made: string[] = [];
afterEach(() => {
  for (const d of made.splice(0)) rmSync(d, { recursive: true, force: true });
});

const env = (results: string) => ({
  SEED_OWNER_EMAIL: "owner@example.com",
  AUDIO_LOCAL_DIR: ".data/audio",
  SEED_QG_RESULTS: results,
});

function steps(over: Partial<SeedSteps> = {}) {
  const reset = vi.fn(async () => {});
  const seed = vi.fn(async () => ({ accounts: [], sets: [], studentHolds: [] }));
  const s: SeedSteps = {
    checkTarget: () => ({ ok: true }),
    loadCandidates,
    reset,
    seed,
    log: () => {},
    ...over,
  };
  return { s, reset, seed };
}

describe("runSeed：防呆順序（不過就不清空資料庫）", () => {
  it("考卷資料夾找不到：中止、寫出路徑，沒有清空資料庫", async () => {
    const { s, reset } = steps();
    const r = await runSeed(env("/nowhere/results"), "/repo", s);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.reason).toContain("/nowhere/results");
    expect(reset).not.toHaveBeenCalled();
  });

  it("合格的考卷不夠 7 份：中止、寫出份數，沒有清空資料庫", async () => {
    const dir = makeFakeResults(fakeTests(6));
    made.push(dir);
    const { s, reset } = steps();
    const r = await runSeed(env(dir), "/repo", s);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.reason).toMatch(/6 份/);
    expect(reset).not.toHaveBeenCalled();
  });

  it("連線不是 dev（checkResetTarget 不過）：中止，不讀考卷、不清空", async () => {
    const load = vi.fn(loadCandidates);
    const { s, reset } = steps({
      checkTarget: () => ({ ok: false, reason: "不是 dev" }),
      loadCandidates: load,
    });
    const r = await runSeed(env("/nowhere"), "/repo", s);
    expect(r).toEqual({ ok: false, reason: "不是 dev" });
    expect(load).not.toHaveBeenCalled();
    expect(reset).not.toHaveBeenCalled();
  });

  it("SEED_OWNER_EMAIL 沒設：還沒檢查連線就中止", async () => {
    const check = vi.fn(() => ({ ok: true as const }));
    const { s, reset } = steps({ checkTarget: check });
    const r = await runSeed({ AUDIO_LOCAL_DIR: "a" }, "/repo", s);
    expect(r.ok).toBe(false);
    expect(check).not.toHaveBeenCalled();
    expect(reset).not.toHaveBeenCalled();
  });

  it("都過了：先清空再寫入，交給 seed 的是 7 份", async () => {
    const dir = makeFakeResults(fakeTests(8));
    made.push(dir);
    const order: string[] = [];
    const { s } = steps({
      reset: async () => {
        order.push("reset");
      },
      seed: async (_config, plan) => {
        order.push(`seed:${plan.picks.length}`);
        return { accounts: [], sets: [], studentHolds: [] };
      },
    });
    const r = await runSeed(env(dir), "/repo", s);
    expect(r.ok).toBe(true);
    expect(order).toEqual(["reset", "seed:7"]);
  });
});
