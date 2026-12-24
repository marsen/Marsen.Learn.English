import { describe, expect, it } from "vitest";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import type { StatsRepository } from "@/domain/stats/statsRepository";
import { GetMonthlyStats } from "./getMonthlyStats";

const actor = (...roles: Role[]): Account => ({
  id: "a",
  email: "a@x.test",
  roles,
  createdAt: new Date(0),
});

const repo = {
  listMonthly: async () => [
    { month: "2026-11", guestBrowsers: 0, loginSent: 0, loginUsed: 0 },
    { month: "2026-10", guestBrowsers: 4, loginSent: 5, loginUsed: 3 },
  ],
  listMonthlySets: async () => [
    {
      month: "2026-10",
      setId: "s1",
      title: "健身房",
      guestStarted: 4,
      guestSubmitted: 2,
      scoreSum: 16,
      totalSum: 20,
      perfect: 1,
    },
    {
      month: "2026-10",
      setId: "s2",
      title: null,
      guestStarted: 1,
      guestSubmitted: 1,
      scoreSum: 0,
      totalSum: 20,
      perfect: 0,
    },
    {
      month: "2026-10",
      setId: "s3",
      title: null,
      guestStarted: 1,
      guestSubmitted: 0,
      scoreSum: 0,
      totalSum: 0,
      perfect: 0,
    },
  ],
} as unknown as StatsRepository;

describe("GetMonthlyStats（#402）", () => {
  it("只有管理員看得到", async () => {
    const q = new GetMonthlyStats(repo);
    expect(await q.execute({ actor: actor("teacher", "student") })).toBeNull();
    expect(await q.execute({ actor: actor() })).toBeNull();
    expect(await q.execute({ actor: actor("admin") })).not.toBeNull();
  });

  it("每月的數字是各考卷加起來，得分率用總分除總題數；沒有人交卷是 null", async () => {
    const view = await new GetMonthlyStats(repo).execute({ actor: actor("admin") });
    expect(view!.months).toEqual([
      {
        month: "2026-11",
        guestBrowsers: 0,
        loginSent: 0,
        loginUsed: 0,
        started: 0,
        submitted: 0,
        averageRate: null,
        perfect: 0,
      },
      {
        month: "2026-10",
        guestBrowsers: 4,
        loginSent: 5,
        loginUsed: 3,
        started: 6,
        submitted: 3,
        averageRate: 0.4,
        perfect: 1,
      },
    ]);
    expect(view!.sets.map((s) => s.averageRate)).toEqual([0.8, 0, null]);
  });
});
