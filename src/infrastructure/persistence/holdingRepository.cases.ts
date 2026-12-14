import { beforeEach, describe, expect, it } from "vitest";
import type { GrantPlan } from "@/domain/collection/grantRule";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import type { ExamAccess, ExamSetStatus } from "@/domain/examSet/examSet";

/** 一套測試資料：repository＋怎麼放題組、帳號 */
export type HoldingFixture = {
  repo: HoldingRepository;
  addSet(
    setId: string,
    over?: { status?: ExamSetStatus; access?: ExamAccess; deleted?: boolean },
  ): Promise<void>;
  /** 新帳號，回傳 id（uuid） */
  addAccount(): Promise<string>;
};

const AT = new Date("2026-12-16T01:00:00Z");

const plan = (accountId: string, over: Partial<GrantPlan> = {}): GrantPlan => ({
  accountId,
  source: "signup",
  eventKey: "signup",
  count: 3,
  pick: "random",
  acquiredAt: AT,
  unlessHolds: ["legacy"],
  ...over,
});

const legacy = (accountId: string, setId: string) => ({
  accountId,
  setId,
  scope: "full" as const,
  source: "legacy" as const,
  sourceRef: null,
  acquiredAt: AT,
  maxUses: null,
});

/**
 * 記憶體版和資料庫版（PGlite）共用的案例（#370）：可解鎖池、冪等、補到 N 份。
 * 斷言只看份數與集合，不看隨機挑到哪幾份，所以不會偶爾失敗。
 */
export function holdingRepositoryCases(
  name: string,
  make: () => Promise<HoldingFixture>,
) {
  describe(`${name}：發放規則的寫入`, () => {
    let f: HoldingFixture;
    let a: string;
    beforeEach(async () => {
      f = await make();
      a = await f.addAccount();
    });

    it("應該只從可解鎖池挑：上架的合格、待審可以，公開、下架、退回、刪除的不行", async () => {
      await f.addSet("ok-approved");
      await f.addSet("ok-pending", { status: "pending_review" });
      await f.addSet("no-public", { access: "public" });
      await f.addSet("no-unlisted", { access: "unlisted" });
      await f.addSet("no-rejected", { status: "rejected" });
      await f.addSet("no-deleted", { deleted: true });
      const given = await f.repo.grantRandom(plan(a, { count: 10 }));
      expect(given.sort()).toEqual(["ok-approved", "ok-pending"]);
      expect([...(await f.repo.activeSetIds(a))].sort()).toEqual([
        "ok-approved",
        "ok-pending",
      ]);
    });

    it("應該在池子夠的時候給 N 份，都在池裡、不重複", async () => {
      for (const id of ["s1", "s2", "s3", "s4", "s5"]) await f.addSet(id);
      const given = await f.repo.grantRandom(plan(a));
      expect(given).toHaveLength(3);
      expect(new Set(given).size).toBe(3);
      for (const id of given) expect(["s1", "s2", "s3", "s4", "s5"]).toContain(id);
    });

    it("應該在同一個 plan 跑第二次時什麼都不給（冪等）", async () => {
      for (const id of ["s1", "s2", "s3", "s4", "s5"]) await f.addSet(id);
      await f.repo.grantRandom(plan(a));
      expect(await f.repo.grantRandom(plan(a))).toEqual([]);
      expect((await f.repo.activeSetIds(a)).size).toBe(3);
    });

    it("應該在同時跑兩次時總數還是 N 份", async () => {
      for (const id of ["s1", "s2", "s3", "s4", "s5", "s6"]) await f.addSet(id);
      await Promise.all([f.repo.grantRandom(plan(a)), f.repo.grantRandom(plan(a))]);
      expect((await f.repo.activeSetIds(a)).size).toBe(3);
    });

    it("應該在池子不夠時給能給的，之後有新考卷再補到 N 份", async () => {
      await f.addSet("s1");
      expect(await f.repo.grantRandom(plan(a))).toEqual(["s1"]);
      await f.addSet("s2");
      await f.addSet("s3");
      await f.addSet("s4");
      expect(await f.repo.grantRandom(plan(a))).toHaveLength(2);
      expect((await f.repo.activeSetIds(a)).size).toBe(3);
      expect(await f.repo.grantRandom(plan(a))).toEqual([]);
    });

    it("應該在帳號有 unlessHolds 的來源時什麼都不給", async () => {
      await f.addSet("s1");
      await f.addSet("s2");
      await f.repo.grant(legacy(a, "s1"));
      expect(await f.repo.grantRandom(plan(a))).toEqual([]);
    });

    it("應該不挑已經擁有的；不同事件鍵各算各的", async () => {
      await f.addSet("s1");
      await f.addSet("s2");
      await f.repo.grant(legacy(a, "s1"));
      const w1 = plan(a, {
        source: "weekly",
        eventKey: "week:2026-12-14",
        count: 1,
        unlessHolds: [],
      });
      expect(await f.repo.grantRandom(w1)).toEqual(["s2"]);
      // 池子空了：不寫，下一週的鍵也一樣什麼都不給
      expect(await f.repo.grantRandom({ ...w1, eventKey: "week:2026-12-21" })).toEqual(
        [],
      );
      // 有新考卷上架：同一週（鍵沒用掉）就拿得到
      await f.addSet("s3");
      expect(await f.repo.grantRandom({ ...w1, eventKey: "week:2026-12-21" })).toEqual([
        "s3",
      ]);
    });

    it("應該只動這個帳號的擁有", async () => {
      await f.addSet("s1");
      const b = await f.addAccount();
      await f.repo.grantRandom(plan(a));
      expect((await f.repo.activeSetIds(b)).size).toBe(0);
      expect(await f.repo.grantRandom(plan(b))).toEqual(["s1"]);
    });

    it("應該說得出池子裡還有沒有這個帳號沒擁有的考卷", async () => {
      expect(await f.repo.hasUnlockable(a)).toBe(false);
      await f.addSet("pub", { access: "public" });
      await f.addSet("rej", { status: "rejected" });
      expect(await f.repo.hasUnlockable(a)).toBe(false);
      await f.addSet("s1", { status: "pending_review" });
      expect(await f.repo.hasUnlockable(a)).toBe(true);
      await f.repo.grant(legacy(a, "s1"));
      expect(await f.repo.hasUnlockable(a)).toBe(false);
    });
  });

  describe(`${name}：新考卷通知`, () => {
    let f: HoldingFixture;
    let a: string;
    beforeEach(async () => {
      f = await make();
      a = await f.addAccount();
    });

    it("應該只列發放規則送的有效擁有，一開始都還沒通知", async () => {
      for (const id of ["s1", "s2", "s3"]) await f.addSet(id);
      await f.repo.grant(legacy(a, "s1"));
      const given = await f.repo.grantRandom(plan(a, { unlessHolds: [] }));
      const grants = await f.repo.activeGrants(a);
      expect(grants.map((g) => g.setId).sort()).toEqual([...given].sort());
      expect(grants.map((g) => g.setId)).not.toContain("s1");
      expect(grants.every((g) => g.notifiedAt === null)).toBe(true);
    });

    it("應該只記這個帳號、指定的那幾份，已記過的不覆蓋", async () => {
      for (const id of ["s1", "s2"]) await f.addSet(id);
      const b = await f.addAccount();
      await f.repo.grantRandom(plan(a, { count: 2 }));
      await f.repo.grantRandom(plan(b, { count: 2 }));
      await f.repo.markNotified(a, ["s1"], AT);
      await f.repo.markNotified(a, ["s1", "s2"], new Date("2026-12-17T00:00:00Z"));
      const mine = new Map((await f.repo.activeGrants(a)).map((g) => [g.setId, g]));
      expect(mine.get("s1")?.notifiedAt?.toISOString()).toBe(AT.toISOString());
      expect(mine.get("s2")?.notifiedAt?.toISOString()).toBe("2026-12-17T00:00:00.000Z");
      expect((await f.repo.activeGrants(b)).every((g) => g.notifiedAt === null)).toBe(
        true,
      );
    });

    it("應該在清單是空的時候什麼都不做", async () => {
      await f.repo.markNotified(a, [], AT);
      expect(await f.repo.activeGrants(a)).toEqual([]);
    });
  });
}
