import { describe, it, expect } from "vitest";
import { canTake, seesUnlisted } from "./access";
import { isUnlockable } from "@/domain/collection/pool";
import { EXAM_ACCESSES, EXAM_SET_STATUSES } from "./examSet";

const approved = { status: "approved" as const };

describe("canTake", () => {
  it("應該讓路人寫公開的合格考卷，但不能寫會員考卷", () => {
    expect(canTake([], { ...approved, access: "public" }, false)).toBe(true);
    expect(canTake([], { ...approved, access: "members" }, false)).toBe(false);
  });

  it("應該讓學生只寫擁有的上架考卷（#370）", () => {
    const set = { ...approved, access: "members" as const };
    expect(canTake(["student"], set, true)).toBe(true);
    expect(canTake(["student"], set, false)).toBe(false);
  });

  it("應該讓學生寫擁有的待審考卷：不等老師審完（#370 定案 4）", () => {
    const set = { status: "pending_review" as const, access: "members" as const };
    expect(canTake(["student"], set, true)).toBe(true);
    expect(canTake(["student"], set, false)).toBe(false);
  });

  it("應該不讓學生開始考老師退回的考卷，就算擁有", () => {
    expect(canTake(["student"], { status: "rejected", access: "members" }, true)).toBe(
      false,
    );
  });

  it("應該讓老師不用擁有就寫所有合格的上架考卷", () => {
    expect(canTake(["teacher"], { ...approved, access: "members" }, false)).toBe(true);
    expect(canTake(["admin", "teacher"], { ...approved, access: "members" }, false)).toBe(
      true,
    );
  });

  it("應該讓老師不用擁有就寫待審的上架考卷：跟學生一樣不等審完（#377）", () => {
    const set = { status: "pending_review" as const, access: "members" as const };
    expect(canTake(["teacher"], set, false)).toBe(true);
    expect(canTake(["teacher", "student"], set, false)).toBe(true);
  });

  it("應該讓管理員兼老師不用擁有就寫待審的上架考卷（#377）", () => {
    const set = { status: "pending_review" as const, access: "members" as const };
    expect(canTake(["admin", "teacher"], set, false)).toBe(true);
    expect(canTake(["admin"], set, false)).toBe(false);
    expect(canTake(["admin"], set, true)).toBe(false);
  });

  it("應該不讓老師寫退回的上架考卷，就算擁有", () => {
    for (const roles of [
      ["teacher"],
      ["admin", "teacher"],
      ["teacher", "student"],
    ] as const)
      for (const holds of [true, false])
        expect(canTake(roles, { status: "rejected", access: "members" }, holds)).toBe(
          false,
        );
  });

  it("應該不讓老師寫下架、已刪除的考卷，不論審稿狀態（#377）", () => {
    for (const status of EXAM_SET_STATUSES) {
      expect(canTake(["teacher"], { status, access: "unlisted" }, false)).toBe(false);
      expect(
        canTake(["teacher"], { status, access: "members", deletedAt: new Date() }, false),
      ).toBe(false);
    }
  });

  it("應該讓老師能考的會員考卷不少於學生擁有後能考的（#377）", () => {
    for (const status of EXAM_SET_STATUSES)
      for (const access of EXAM_ACCESSES) {
        const set = { status, access };
        if (canTake(["student"], set, true))
          expect(canTake(["teacher"], set, false)).toBe(true);
        // 老師沒擁有能考的＝在池的條件內（會員考卷）
        if (access !== "public")
          expect(canTake(["teacher"], set, false)).toBe(isUnlockable(set));
      }
  });

  it("應該讓老師兼學生寫擁有的待審考卷", () => {
    const set = { status: "pending_review" as const, access: "members" as const };
    expect(canTake(["teacher", "student"], set, true)).toBe(true);
  });

  it("應該不讓只有管理員角色的帳號寫考卷，就算擁有", () => {
    expect(canTake(["admin"], { ...approved, access: "public" }, true)).toBe(false);
    expect(canTake(["admin"], { ...approved, access: "members" }, true)).toBe(false);
  });

  it("應該不讓路人靠擁有寫會員考卷", () => {
    expect(canTake([], { ...approved, access: "members" }, true)).toBe(false);
  });

  it("應該不讓任何人寫已刪除的考卷（就算開放對象還是公開、就算擁有）", () => {
    const deleted = { ...approved, access: "public" as const, deletedAt: new Date() };
    for (const roles of [[], ["student"], ["teacher"]] as const) {
      expect(canTake(roles, deleted, true)).toBe(false);
      expect(canTake(roles, { ...deleted, deletedAt: null }, false)).toBe(true);
    }
    expect(
      canTake(
        ["student"],
        { ...approved, access: "members", deletedAt: new Date() },
        true,
      ),
    ).toBe(false);
  });

  it("應該不讓任何人寫下架的考卷，就算擁有", () => {
    for (const roles of [[], ["student"], ["teacher"], ["admin", "teacher"]] as const) {
      expect(canTake(roles, { ...approved, access: "unlisted" }, true)).toBe(false);
    }
  });

  it("應該讓路人和會員寫公開考卷，不論審稿狀態、不論擁有", () => {
    for (const status of ["pending_review", "rejected", "approved"] as const) {
      expect(canTake([], { status, access: "public" }, false)).toBe(true);
      expect(canTake(["student"], { status, access: "public" }, false)).toBe(true);
    }
  });

  it("應該不讓只有管理員角色的帳號寫待審的公開考卷", () => {
    expect(
      canTake(["admin"], { status: "pending_review", access: "public" }, false),
    ).toBe(false);
  });

  it("應該跟可解鎖池一致：會員考卷學生擁有後，能不能考＝在不在池的條件內", () => {
    for (const status of EXAM_SET_STATUSES)
      for (const access of EXAM_ACCESSES) {
        if (access === "public") continue;
        const set = { status, access };
        expect(canTake(["student"], set, true)).toBe(isUnlockable(set));
      }
  });
});

describe("seesUnlisted", () => {
  it("應該只有老師、管理員看得到下架的考卷，學生、路人看不到", () => {
    expect(seesUnlisted(["teacher"])).toBe(true);
    expect(seesUnlisted(["admin"])).toBe(true);
    expect(seesUnlisted(["student", "teacher"])).toBe(true);
    expect(seesUnlisted(["student"])).toBe(false);
    expect(seesUnlisted([])).toBe(false);
  });
});
