import { describe, expect, it } from "vitest";
import { countByRoleFilter, matchesRoleFilter } from "./roleFilter";

describe("帳號的角色篩選", () => {
  it("全部：每個帳號都算，包含沒有角色的", () => {
    expect(matchesRoleFilter([], "all")).toBe(true);
    expect(matchesRoleFilter(["student"], "all")).toBe(true);
  });

  it("某個角色：有這個角色就算，多角色的帳號每個角色都算", () => {
    expect(matchesRoleFilter(["admin", "teacher"], "teacher")).toBe(true);
    expect(matchesRoleFilter(["admin", "teacher"], "admin")).toBe(true);
    expect(matchesRoleFilter(["admin", "teacher"], "student")).toBe(false);
  });

  it("沒有角色：只算一個角色都沒有的", () => {
    expect(matchesRoleFilter([], "none")).toBe(true);
    expect(matchesRoleFilter(["student"], "none")).toBe(false);
  });

  it("應該算出每個篩選的帳號數", () => {
    expect(
      countByRoleFilter([
        { roles: ["admin", "teacher"] },
        { roles: ["student"] },
        { roles: ["student"] },
        { roles: [] },
      ]),
    ).toEqual({ all: 4, admin: 1, teacher: 1, student: 2, none: 1 });
  });
});
