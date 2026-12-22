import { beforeEach, describe, expect, it } from "vitest";
import type { InviteRepository } from "@/domain/invite/inviteRepository";

/** 一套測試資料：repository＋怎麼放帳號、撤銷碼 */
export type InviteFixture = {
  repo: InviteRepository;
  /** 新帳號，回傳 id（uuid） */
  addAccount(): Promise<string>;
  /** 撤銷一個碼（port 沒有撤銷，測試直接改資料） */
  revoke(code: string): Promise<void>;
};

const AT = new Date("2026-12-22T01:00:00Z");
const CODE_A = "aaaaaaaaaaaa";
const CODE_B = "bbbbbbbbbbbb";

/** 記憶體版和資料庫版（PGlite）共用的案例（#354） */
export function inviteRepositoryCases(name: string, make: () => Promise<InviteFixture>) {
  describe(`${name}：邀請碼`, () => {
    let f: InviteFixture;
    let a: string;
    beforeEach(async () => {
      f = await make();
      a = await f.addAccount();
    });

    it("應該在還沒有碼時回 null，產生之後查得到是誰的", async () => {
      expect(await f.repo.activeCodeOf(a)).toBeNull();
      expect(await f.repo.ownerOfActiveCode(CODE_A)).toBeNull();
      await f.repo.createCode(a, CODE_A, AT);
      expect(await f.repo.activeCodeOf(a)).toBe(CODE_A);
      expect(await f.repo.ownerOfActiveCode(CODE_A)).toBe(a);
    });

    it("應該在已經有碼時不再寫，碼不變", async () => {
      await f.repo.createCode(a, CODE_A, AT);
      await f.repo.createCode(a, CODE_B, AT);
      expect(await f.repo.activeCodeOf(a)).toBe(CODE_A);
      expect(await f.repo.ownerOfActiveCode(CODE_B)).toBeNull();
    });

    it("應該在同時產碼時只留一個", async () => {
      await Promise.all([
        f.repo.createCode(a, CODE_A, AT),
        f.repo.createCode(a, CODE_B, AT),
      ]);
      const owners = [
        await f.repo.ownerOfActiveCode(CODE_A),
        await f.repo.ownerOfActiveCode(CODE_B),
      ];
      expect(owners.filter((o) => o === a)).toHaveLength(1);
    });

    it("應該不搶走別人的碼", async () => {
      const b = await f.addAccount();
      await f.repo.createCode(a, CODE_A, AT);
      await f.repo.createCode(b, CODE_A, AT);
      expect(await f.repo.ownerOfActiveCode(CODE_A)).toBe(a);
      expect(await f.repo.activeCodeOf(b)).toBeNull();
    });

    it("應該讓撤銷的碼查不到，之後可以有新的", async () => {
      await f.repo.createCode(a, CODE_A, AT);
      await f.revoke(CODE_A);
      expect(await f.repo.ownerOfActiveCode(CODE_A)).toBeNull();
      expect(await f.repo.activeCodeOf(a)).toBeNull();
      await f.repo.createCode(a, CODE_B, AT);
      expect(await f.repo.activeCodeOf(a)).toBe(CODE_B);
    });
  });

  describe(`${name}：邀請紀錄`, () => {
    let f: InviteFixture;
    let inviter: string;
    let friend: string;
    beforeEach(async () => {
      f = await make();
      inviter = await f.addAccount();
      friend = await f.addAccount();
    });

    const record = (inviteeId: string, inviterId = inviter) =>
      f.repo.recordInvitation({ inviteeId, inviterId, code: CODE_A, at: AT });

    it("應該在沒有紀錄時是沒被邀請、0 位朋友", async () => {
      expect(await f.repo.factsFor(inviter)).toEqual({ invited: false, friendCount: 0 });
    });

    it("應該記下雙方：朋友是被邀請的、邀請人多 1 位朋友", async () => {
      expect(await record(friend)).toBe(true);
      expect(await f.repo.factsFor(friend)).toEqual({ invited: true, friendCount: 0 });
      expect(await f.repo.factsFor(inviter)).toEqual({ invited: false, friendCount: 1 });
      await record(await f.addAccount());
      expect(await f.repo.factsFor(inviter)).toEqual({ invited: false, friendCount: 2 });
    });

    it("應該一個人最多被邀請一次：重複、同時、換別人邀請都不再寫", async () => {
      const other = await f.addAccount();
      const wrote = await Promise.all([record(friend), record(friend)]);
      expect(wrote.filter(Boolean)).toHaveLength(1);
      expect(await record(friend, other)).toBe(false);
      expect((await f.repo.factsFor(inviter)).friendCount).toBe(1);
      expect((await f.repo.factsFor(other)).friendCount).toBe(0);
    });
  });
}
