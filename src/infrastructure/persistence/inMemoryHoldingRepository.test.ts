import { describe, expect, it } from "vitest";
import type { NewHolding } from "@/domain/collection/holding";
import type { ExamSet } from "@/domain/examSet/examSet";
import { InMemoryHoldingRepository } from "./inMemoryHoldingRepository";
import { holdingRepositoryCases } from "./holdingRepository.cases";

const holding = (over: Partial<NewHolding> = {}): NewHolding => ({
  accountId: "a1",
  setId: "set-1",
  scope: "full",
  source: "legacy",
  sourceRef: null,
  acquiredAt: new Date("2026-12-11T00:00:00Z"),
  maxUses: null,
  ...over,
});

describe("記憶體版擁有 repository", () => {
  it("第一次給會寫入，回 true", async () => {
    const repo = new InMemoryHoldingRepository();
    expect(await repo.grant(holding())).toBe(true);
    expect(repo.all()).toHaveLength(1);
  });

  it("同一帳號、題組、範圍已有有效的一筆：不寫，回 false", async () => {
    const repo = new InMemoryHoldingRepository();
    await repo.grant(holding());
    expect(await repo.grant(holding({ source: "trial" }))).toBe(false);
    expect(repo.all()).toHaveLength(1);
  });

  it("不同範圍、不同題組、不同帳號可以並存", async () => {
    const repo = new InMemoryHoldingRepository();
    await repo.grant(holding());
    expect(await repo.grant(holding({ scope: "s1" }))).toBe(true);
    expect(await repo.grant(holding({ setId: "set-2" }))).toBe(true);
    expect(await repo.grant(holding({ accountId: "a2" }))).toBe(true);
    expect(repo.all()).toHaveLength(4);
  });

  it("放掉之後可以再拿到，舊的那筆留著", async () => {
    const repo = new InMemoryHoldingRepository();
    await repo.grant(holding());
    repo.release("a1", "set-1", "full", new Date("2026-12-12T00:00:00Z"));
    expect(await repo.grant(holding())).toBe(true);
    expect(repo.all().map((h) => h.releasedAt === null)).toEqual([false, true]);
  });
});

holdingRepositoryCases("記憶體版", async () => {
  const sets: ExamSet[] = [];
  let n = 0;
  const repo = new InMemoryHoldingRepository({ list: async () => sets });
  return {
    repo,
    async addSet(setId, over = {}) {
      sets.push({
        setId,
        title: setId,
        status: over.status ?? "approved",
        access: over.access ?? "members",
        deletedAt: over.deleted ? new Date() : null,
      } as ExamSet);
    },
    async addAccount() {
      n += 1;
      return `account-${n}`;
    },
    async release(accountId, setId) {
      repo.release(accountId, setId, "full", new Date());
    },
  };
});
