import { describe, it, expect } from "vitest";
import type { Role } from "@/domain/account/role";
import {
  invitedRule,
  inviteRule,
  perfectRule,
  plansFor,
  signupRule,
  weeklyRule,
  type GrantEvent,
} from "./grantRule";

const tw = (iso: string) => new Date(`${iso}+08:00`);
const config = { signupCount: 3, inviteMax: 5 };

function visit(
  roles: Role[],
  createdAt: string,
  at: string,
  invite: { invited?: boolean; invitedFriends?: number } = {},
): GrantEvent {
  return {
    type: "visit",
    accountId: "a1",
    roles,
    accountCreatedAt: tw(createdAt),
    at: tw(at),
    invited: false,
    invitedFriends: 0,
    ...invite,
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
    expect(signupRule.plan(e, { ...config, signupCount: 5 })?.count).toBe(5);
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

/** 註冊當週看考卷（不會有每週送） */
const inviteVisit = (
  roles: Role[],
  invite: { invited?: boolean; invitedFriends?: number },
) => visit(roles, "2026-12-22T09:00:00", "2026-12-22T09:01:00", invite);

describe("受邀註冊送（#354）", () => {
  it("應該給透過邀請連結註冊的學生 1 份，鍵固定", () => {
    const e = inviteVisit(["student"], { invited: true });
    expect(invitedRule.plan(e, config)).toEqual({
      accountId: "a1",
      source: "invited",
      eventKey: "invited",
      count: 1,
      pick: "random",
      acquiredAt: e.at,
      unlessHolds: [],
    });
  });

  it("應該不給不是被邀請的、沒有學生角色的、交卷事件", () => {
    expect(invitedRule.plan(inviteVisit(["student"], {}), config)).toBeNull();
    expect(
      invitedRule.plan(inviteVisit(["teacher"], { invited: true }), config),
    ).toBeNull();
    expect(invitedRule.plan(handIn(["student"]), config)).toBeNull();
  });
});

describe("邀請朋友送（#354）", () => {
  const countFor = (invitedFriends: number, inviteMax = 5) =>
    inviteRule.plan(inviteVisit(["student"], { invitedFriends }), {
      ...config,
      inviteMax,
    })?.count;

  it("應該每位朋友給 1 份，鍵固定", () => {
    const e = inviteVisit(["student"], { invitedFriends: 2 });
    expect(inviteRule.plan(e, config)).toEqual({
      accountId: "a1",
      source: "invite",
      eventKey: "invite",
      count: 2,
      pick: "random",
      acquiredAt: e.at,
      unlessHolds: [],
    });
  });

  it("應該沒有朋友註冊時不給", () => {
    expect(countFor(0)).toBeUndefined();
  });

  it("應該最多給到上限，上限調大就跟著變多", () => {
    expect(countFor(5)).toBe(5);
    expect(countFor(6)).toBe(5);
    expect(countFor(6, 10)).toBe(6);
  });

  it("應該不給沒有學生角色的帳號、交卷事件", () => {
    for (const roles of [["teacher"], ["admin"], []] as Role[][])
      expect(
        inviteRule.plan(inviteVisit(roles, { invitedFriends: 2 }), config),
      ).toBeNull();
    expect(inviteRule.plan(handIn(["student"]), config)).toBeNull();
  });
});

describe("plansFor", () => {
  it("應該把邀請的兩條排在註冊送、每週送後面", () => {
    const plans = plansFor(
      visit(["student"], "2026-11-01T00:00:00", "2026-12-16T09:00:00", {
        invited: true,
        invitedFriends: 1,
      }),
      config,
    );
    expect(plans.map((p) => p.source)).toEqual(["signup", "weekly", "invited", "invite"]);
  });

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
