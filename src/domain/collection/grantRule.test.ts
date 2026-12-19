import { describe, it, expect } from "vitest";
import type { Role } from "@/domain/account/role";
import {
  perfectRule,
  plansFor,
  signupRule,
  weeklyRule,
  type GrantEvent,
} from "./grantRule";

const tw = (iso: string) => new Date(`${iso}+08:00`);
const config = { signupCount: 3 };

function visit(roles: Role[], createdAt: string, at: string): GrantEvent {
  return {
    type: "visit",
    accountId: "a1",
    roles,
    accountCreatedAt: tw(createdAt),
    at: tw(at),
  };
}

describe("註冊送", () => {
  it("應該給學生 N 份，鍵固定、有 legacy 的不給", () => {
    const e = visit(["student"], "2026-12-15T09:00:00", "2026-12-15T09:01:00");
    expect(signupRule.plan(e, config)).toEqual({
      accountId: "a1",
      source: "signup",
      eventKey: "signup",
      count: 3,
      pick: "random",
      acquiredAt: e.at,
      unlessHolds: ["legacy"],
    });
  });

  it("應該照設定的份數給", () => {
    const e = visit(["student"], "2026-12-15T09:00:00", "2026-12-15T09:01:00");
    expect(signupRule.plan(e, { signupCount: 5 })?.count).toBe(5);
  });

  it("應該不給沒有學生角色的帳號", () => {
    for (const roles of [["teacher"], ["admin"], [], ["admin", "teacher"]] as Role[][])
      expect(
        signupRule.plan(
          visit(roles, "2026-12-01T00:00:00", "2026-12-15T09:00:00"),
          config,
        ),
      ).toBeNull();
  });
});

describe("每週送", () => {
  it("應該給上週以前註冊的學生 1 份，鍵是這週星期一", () => {
    const e = visit(["student"], "2026-12-10T09:00:00", "2026-12-16T20:00:00");
    expect(weeklyRule.plan(e, config)).toEqual({
      accountId: "a1",
      source: "weekly",
      eventKey: "week:2026-12-14",
      count: 1,
      pick: "random",
      acquiredAt: e.at,
      unlessHolds: [],
    });
  });

  it("應該讓同一週的鍵一樣、下一週換新鍵（不累積：鍵只有這週）", () => {
    const key = (at: string) =>
      weeklyRule.plan(visit(["student"], "2026-11-01T00:00:00", at), config)?.eventKey;
    expect(key("2026-12-14T00:00:00")).toBe(key("2026-12-20T23:59:59"));
    expect(key("2026-12-21T00:00:00")).toBe("week:2026-12-21");
  });

  it("應該不給這週才註冊的學生（註冊那週已經拿了註冊送的）", () => {
    expect(
      weeklyRule.plan(
        visit(["student"], "2026-12-14T00:00:00", "2026-12-16T09:00:00"),
        config,
      ),
    ).toBeNull();
    expect(
      weeklyRule.plan(
        visit(["student"], "2026-12-13T23:59:59", "2026-12-16T09:00:00"),
        config,
      ),
    ).not.toBeNull();
  });

  it("應該不給沒有學生角色的帳號", () => {
    expect(
      weeklyRule.plan(
        visit(["teacher"], "2026-11-01T00:00:00", "2026-12-16T09:00:00"),
        config,
      ),
    ).toBeNull();
  });
});

function handIn(
  roles: Role[],
  over: { perfectFullExam?: boolean; firstHandIn?: boolean } = {},
): GrantEvent {
  return {
    type: "handIn",
    accountId: "a1",
    roles,
    setId: "full-01",
    at: tw("2026-12-18T20:00:00"),
    perfectFullExam: true,
    firstHandIn: true,
    ...over,
  };
}

describe("滿分送（#381）", () => {
  it("應該在學生第一次交完整考卷全對時給 1 份，鍵是那份考卷、拿到時間是交卷時間", () => {
    const e = handIn(["student"]);
    expect(perfectRule.plan(e, config)).toEqual({
      accountId: "a1",
      source: "perfect",
      eventKey: "set:full-01",
      count: 1,
      pick: "random",
      acquiredAt: e.at,
      unlessHolds: [],
    });
  });

  it("應該也給同時是老師的學生", () => {
    expect(perfectRule.plan(handIn(["teacher", "student"]), config)).not.toBeNull();
  });

  it("應該不給不是全對、不是第一次交卷的", () => {
    expect(
      perfectRule.plan(handIn(["student"], { perfectFullExam: false }), config),
    ).toBeNull();
    expect(
      perfectRule.plan(handIn(["student"], { firstHandIn: false }), config),
    ).toBeNull();
  });

  it("應該不給沒有學生角色的帳號（老師、管理員、沒有角色）", () => {
    for (const roles of [["teacher"], ["admin"], [], ["admin", "teacher"]] as Role[][])
      expect(perfectRule.plan(handIn(roles), config)).toBeNull();
  });

  it("應該不在看考卷時跑；註冊送、每週送也不在交卷時跑", () => {
    expect(
      perfectRule.plan(
        visit(["student"], "2026-11-01T00:00:00", "2026-12-16T09:00:00"),
        config,
      ),
    ).toBeNull();
    expect(signupRule.plan(handIn(["student"]), config)).toBeNull();
    expect(weeklyRule.plan(handIn(["student"]), config)).toBeNull();
  });
});

describe("plansFor", () => {
  it("應該照順序列出條件成立的規則：註冊送先、每週送後", () => {
    const plans = plansFor(
      visit(["student"], "2026-11-01T00:00:00", "2026-12-16T09:00:00"),
      config,
    );
    expect(plans.map((p) => p.source)).toEqual(["signup", "weekly"]);
  });

  it("應該在交卷事件只列滿分送", () => {
    expect(plansFor(handIn(["student"]), config).map((p) => p.source)).toEqual([
      "perfect",
    ]);
  });

  it("應該對老師一條都不列", () => {
    expect(
      plansFor(visit(["teacher"], "2026-11-01T00:00:00", "2026-12-16T09:00:00"), config),
    ).toEqual([]);
  });
});
