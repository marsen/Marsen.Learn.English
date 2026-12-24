import { describe, expect, it } from "vitest";
import type { MonthToClose, StatsRepository } from "@/domain/stats/statsRepository";
import { RunStatsCleanup } from "./runStatsCleanup";

/** 只記呼叫順序的假 repository；SQL 由 drizzleStatsRepository.pglite.test.ts 測 */
function fake(options: {
  earliest?: string;
  closed?: string[];
  failOn?: "close" | "loginTokens";
}) {
  const calls: string[] = [];
  const closes: MonthToClose[] = [];
  const repo: StatsRepository = {
    earliestRecordAt: async () => (options.earliest ? new Date(options.earliest) : null),
    closedMonths: async () => options.closed ?? [],
    closeMonth: async (m) => {
      if (options.failOn === "close") throw new Error("boom");
      calls.push(`close ${m.month}`);
      closes.push(m);
      return true;
    },
    deleteLoginTokens: async (before) => {
      if (options.failOn === "loginTokens") throw new Error("boom");
      calls.push(`tokens ${before.toISOString()}`);
      return 3;
    },
    deleteGuestAttempts: async (before) => {
      calls.push(`attempts ${before.toISOString()}`);
      return 2;
    },
    listMonthly: async () => [],
    listMonthlySets: async () => [],
  };
  const steps: string[] = [];
  const run = (now: string) =>
    new RunStatsCleanup(repo).execute({
      now: new Date(now),
      onStep: (s) => steps.push(s),
    });
  return { calls, closes, steps, run };
}

describe("RunStatsCleanup（#402）", () => {
  it("應該先月結全部到期的月份，再刪登入碼，最後刪路人作答", async () => {
    const f = fake({ earliest: "2026-10-20T00:00:00Z" });
    expect(await f.run("2026-12-24T00:00:00Z")).toEqual({
      closedMonths: ["2026-10", "2026-11"],
      loginTokensDeleted: 3,
      guestAttemptsDeleted: 2,
    });
    expect(f.calls).toEqual([
      "close 2026-10",
      "close 2026-11",
      "tokens 2026-06-27T00:00:00.000Z",
      "attempts 2024-12-24T00:00:00.000Z",
    ]);
    expect(f.steps).toEqual(["closeMonths", "loginTokens", "guestAttempts"]);
  });

  it("月份範圍照台灣時區，月結時間用傳進來的 now", async () => {
    const f = fake({ earliest: "2026-10-31T16:00:00Z" }); // 台灣 11/1 00:00
    await f.run("2026-12-24T00:00:00Z");
    expect(f.closes).toEqual([
      {
        month: "2026-11",
        from: new Date("2026-10-31T16:00:00Z"),
        to: new Date("2026-11-30T16:00:00Z"),
        closedAt: new Date("2026-12-24T00:00:00Z"),
      },
    ]);
  });

  it("月底滿 7 天那一刻才月結（台灣 8 號 00:00）", async () => {
    const early = fake({ earliest: "2026-12-10T00:00:00Z" });
    expect((await early.run("2027-01-07T15:59:59.999Z")).closedMonths).toEqual([]);
    const due = fake({ earliest: "2026-12-10T00:00:00Z" });
    expect((await due.run("2027-01-07T16:00:00Z")).closedMonths).toEqual(["2026-12"]);
  });

  it("已月結的跳過，中間漏掉的補上；明細刪光了也從最早已月結的算起", async () => {
    const f = fake({ closed: ["2026-08", "2026-10"] });
    expect((await f.run("2026-12-24T00:00:00Z")).closedMonths).toEqual([
      "2026-09",
      "2026-11",
    ]);
  });

  it("完全沒有資料就不月結", async () => {
    expect((await fake({}).run("2026-12-24T00:00:00Z")).closedMonths).toEqual([]);
  });

  it("月結失敗就停，不刪任何東西", async () => {
    const f = fake({ earliest: "2026-10-20T00:00:00Z", failOn: "close" });
    await expect(f.run("2026-12-24T00:00:00Z")).rejects.toThrow("boom");
    expect(f.calls).toEqual([]);
    expect(f.steps).toEqual(["closeMonths"]);
  });

  it("刪登入碼失敗就停，不往下刪路人作答", async () => {
    const f = fake({ earliest: "2026-12-20T00:00:00Z", failOn: "loginTokens" });
    await expect(f.run("2026-12-24T00:00:00Z")).rejects.toThrow("boom");
    expect(f.calls).toEqual([]);
    expect(f.steps).toEqual(["closeMonths", "loginTokens"]);
  });
});
