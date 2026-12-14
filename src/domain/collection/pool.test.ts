import { describe, it, expect } from "vitest";
import { isUnlockable } from "./pool";

describe("isUnlockable", () => {
  it("應該讓上架的合格、待審考卷進可解鎖池", () => {
    expect(isUnlockable({ status: "approved", access: "members" })).toBe(true);
    expect(isUnlockable({ status: "pending_review", access: "members" })).toBe(true);
  });

  it("應該不讓老師退回的考卷進可解鎖池", () => {
    expect(isUnlockable({ status: "rejected", access: "members" })).toBe(false);
  });

  it("應該不讓公開、下架的考卷進可解鎖池", () => {
    expect(isUnlockable({ status: "approved", access: "public" })).toBe(false);
    expect(isUnlockable({ status: "approved", access: "unlisted" })).toBe(false);
  });

  it("應該不讓已刪除的考卷進可解鎖池", () => {
    const set = { status: "approved" as const, access: "members" as const };
    expect(isUnlockable({ ...set, deletedAt: new Date() })).toBe(false);
    expect(isUnlockable({ ...set, deletedAt: null })).toBe(true);
  });
});
