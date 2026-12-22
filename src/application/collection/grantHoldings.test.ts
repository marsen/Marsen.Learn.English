import { beforeEach, describe, expect, it } from "vitest";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import type { ExamSet } from "@/domain/examSet/examSet";
import { InMemoryHoldingRepository } from "@/infrastructure/persistence/inMemoryHoldingRepository";
import { InMemoryInviteRepository } from "@/infrastructure/persistence/inMemoryInviteRepository";
import { GrantHoldings } from "./grantHoldings";

const tw = (iso: string) => new Date(`${iso}+08:00`);

let sets: ExamSet[];
let holdings: InMemoryHoldingRepository;
let invites: InMemoryInviteRepository;
let grants: GrantHoldings;

const addSet = (setId: string, over: Partial<ExamSet> = {}) =>
  sets.push({
    setId,
    status: "approved",
    access: "members",
    deletedAt: null,
    ...over,
  } as ExamSet);

const account = (roles: Role[], createdAt: string, id = "a1"): Account => ({
  id,
  email: `${id}@x.test`,
  roles,
  createdAt: tw(createdAt),
});

const owned = async (a: Account) => (await holdings.activeSetIds(a.id)).size;
const bySource = (source: string) => holdings.all().filter((h) => h.source === source);

beforeEach(() => {
  sets = [];
  holdings = new InMemoryHoldingRepository({ list: async () => sets });
  invites = new InMemoryInviteRepository();
  grants = new GrantHoldings(holdings, { signupCount: 3, inviteMax: 5 }, invites);
  for (const id of ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8"]) addSet(id);
});

describe("GrantHoldings：註冊送", () => {
  it("應該在新學生第一次看考卷時送 N 份，再看不多送", async () => {
    const a = account(["student"], "2026-12-15T09:00:00");
    const first = await grants.visit(a, tw("2026-12-15T09:01:00"));
    expect(first).toEqual([{ source: "signup", setIds: expect.any(Array) }]);
    expect(first[0].setIds).toHaveLength(3);
    expect(await grants.visit(a, tw("2026-12-15T10:00:00"))).toEqual([]);
    expect(await owned(a)).toBe(3);
  });

  it("應該照設定的份數送", async () => {
    const a = account(["student"], "2026-12-15T09:00:00");
    await new GrantHoldings(
      holdings,
      { signupCount: 5, inviteMax: 5 },
      new InMemoryInviteRepository(),
    ).visit(a, tw("2026-12-15T09:01:00"));
    expect(await owned(a)).toBe(5);
  });

  it("應該在池子不夠時先給能給的，之後上架新考卷再看就補到 N 份", async () => {
    sets = [];
    addSet("only");
    const a = account(["student"], "2026-12-15T09:00:00");
    await grants.visit(a, tw("2026-12-15T09:01:00"));
    expect(await owned(a)).toBe(1);
    addSet("new-1");
    addSet("new-2");
    addSet("new-3");
    await grants.visit(a, tw("2026-12-15T12:00:00"));
    expect(await owned(a)).toBe(3);
    expect(bySource("signup")).toHaveLength(3);
  });

  it("應該不送給有 legacy 的既有會員", async () => {
    const a = account(["student"], "2026-12-15T09:00:00");
    await holdings.grant({
      accountId: a.id,
      setId: "s1",
      scope: "full",
      source: "legacy",
      sourceRef: null,
      acquiredAt: tw("2026-12-01T00:00:00"),
      maxUses: null,
    });
    await grants.visit(a, tw("2026-12-15T09:01:00"));
    expect(bySource("signup")).toEqual([]);
  });

  it("應該不把路人認領的公開考卷算在 N 份裡", async () => {
    addSet("trial", { access: "public" });
    const a = account(["student"], "2026-12-15T09:00:00");
    await holdings.grant({
      accountId: a.id,
      setId: "trial",
      scope: "full",
      source: "trial",
      sourceRef: null,
      acquiredAt: tw("2026-12-15T09:00:00"),
      maxUses: null,
    });
    await grants.visit(a, tw("2026-12-15T09:01:00"));
    expect(bySource("signup")).toHaveLength(3);
    expect(await owned(a)).toBe(4);
  });

  it("應該不送給老師、管理員、沒有角色的帳號", async () => {
    for (const roles of [["teacher"], ["admin"], [], ["admin", "teacher"]] as Role[][]) {
      await grants.visit(
        account(roles, "2026-11-01T00:00:00"),
        tw("2026-12-15T09:00:00"),
      );
    }
    expect(holdings.all()).toEqual([]);
  });
});

describe("GrantHoldings：每週送", () => {
  it("應該在上週以前註冊的學生這週第一次看時送 1 份，同週再看不多送", async () => {
    const a = account(["student"], "2026-12-01T09:00:00");
    await grants.visit(a, tw("2026-12-02T09:00:00")); // 註冊那週：只有註冊送
    expect(bySource("weekly")).toEqual([]);
    expect(await grants.visit(a, tw("2026-12-08T09:00:00"))).toEqual([
      { source: "weekly", setIds: [expect.any(String)] },
    ]);
    expect(await grants.visit(a, tw("2026-12-14T23:00:00"))).not.toEqual([]); // 12/14 是下一週
    expect(await grants.visit(a, tw("2026-12-20T23:59:00"))).toEqual([]);
    expect(bySource("weekly").map((h) => h.sourceRef)).toEqual([
      "week:2026-12-07#1",
      "week:2026-12-14#1",
    ]);
  });

  it("應該不累積：好幾週沒來，回來只送 1 份", async () => {
    const a = account(["student"], "2026-11-03T09:00:00");
    await grants.visit(a, tw("2026-11-04T09:00:00")); // 註冊那週
    await grants.visit(a, tw("2026-12-16T09:00:00"));
    expect(bySource("weekly")).toHaveLength(1);
  });

  it("應該在擁有全部時不送；同一週有新考卷上架再來看就拿到", async () => {
    sets = [];
    addSet("s1");
    const a = account(["student"], "2026-11-01T09:00:00");
    await holdings.grant({
      accountId: a.id,
      setId: "s1",
      scope: "full",
      source: "legacy",
      sourceRef: null,
      acquiredAt: tw("2026-11-01T09:00:00"),
      maxUses: null,
    });
    await grants.visit(a, tw("2026-12-15T09:00:00"));
    expect(bySource("weekly")).toEqual([]);
    expect(await holdings.hasUnlockable(a.id)).toBe(false);
    addSet("s2", { status: "pending_review" });
    await grants.visit(a, tw("2026-12-16T09:00:00"));
    expect(bySource("weekly").map((h) => h.setId)).toEqual(["s2"]);
  });

  it("應該送給有 legacy 的既有會員（他們拿不到註冊送，新考卷靠每週送）", async () => {
    const a = account(["student"], "2026-11-01T09:00:00");
    await holdings.grant({
      accountId: a.id,
      setId: "s1",
      scope: "full",
      source: "legacy",
      sourceRef: null,
      acquiredAt: tw("2026-11-01T09:00:00"),
      maxUses: null,
    });
    await grants.visit(a, tw("2026-12-15T09:00:00"));
    expect(bySource("signup")).toEqual([]);
    expect(bySource("weekly")).toHaveLength(1);
    expect(bySource("weekly")[0].setId).not.toBe("s1");
  });

  it("應該不送給只有老師角色的帳號", async () => {
    await grants.visit(
      account(["teacher"], "2026-11-01T00:00:00"),
      tw("2026-12-15T09:00:00"),
    );
    expect(holdings.all()).toEqual([]);
  });
});

describe("GrantHoldings：邀請朋友（#354）", () => {
  const NOW = tw("2026-12-22T09:01:00");
  const inviter = account(["student"], "2026-12-22T08:00:00", "inviter");
  const friend = account(["student"], "2026-12-22T09:00:00", "friend");

  const addFriend = (inviteeId: string) =>
    invites.recordInvitation({
      inviteeId,
      inviterId: inviter.id,
      code: "aaaaaaaaaaaa",
      at: NOW,
    });
  const count = (a: Account, source: string) =>
    bySource(source).filter((h) => h.accountId === a.id).length;

  beforeEach(() => {
    for (const id of ["s9", "s10", "s11", "s12"]) addSet(id);
  });

  it("應該讓朋友拿到註冊送 3 份＋1 份，邀請人下次看多 1 份", async () => {
    await grants.visit(inviter, NOW);
    expect(count(inviter, "invite")).toBe(0);
    await addFriend(friend.id);
    await grants.visit(friend, NOW);
    await grants.visit(inviter, NOW);
    expect([count(friend, "signup"), count(friend, "invited")]).toEqual([3, 1]);
    expect([count(inviter, "signup"), count(inviter, "invite")]).toEqual([3, 1]);
    expect(await owned(friend)).toBe(4);
    expect(await owned(inviter)).toBe(4);
  });

  it("應該在重複看、同時看時都不多發", async () => {
    await addFriend(friend.id);
    for (const a of [inviter, friend]) {
      await Promise.all([grants.visit(a, NOW), grants.visit(a, NOW)]);
      await grants.visit(a, NOW);
    }
    expect(count(friend, "invited")).toBe(1);
    expect(count(inviter, "invite")).toBe(1);
  });

  it("應該讓邀請人累計最多 5 份，第 6 位朋友照樣拿 1 份", async () => {
    for (let i = 1; i <= 5; i++) {
      await addFriend(`f${i}`);
      await grants.visit(inviter, NOW);
      expect(count(inviter, "invite")).toBe(i);
    }
    await addFriend(friend.id);
    await grants.visit(inviter, NOW);
    await grants.visit(friend, NOW);
    expect(count(inviter, "invite")).toBe(5);
    expect(count(friend, "invited")).toBe(1);
  });

  it("應該在池子空時不發也不報錯，新考卷上架後下次看補發", async () => {
    sets = [];
    await addFriend(friend.id);
    expect(await grants.visit(friend, NOW)).toEqual([]);
    expect(await grants.visit(inviter, NOW)).toEqual([]);
    for (const id of ["n1", "n2", "n3", "n4"]) addSet(id);
    await grants.visit(friend, NOW);
    await grants.visit(inviter, NOW);
    expect(count(friend, "invited")).toBe(1);
    expect(count(inviter, "invite")).toBe(1);
  });

  it("應該在邀請人沒有學生角色的期間不發，恢復後補發", async () => {
    await addFriend(friend.id);
    await grants.visit({ ...inviter, roles: ["teacher"] }, NOW);
    expect(await owned(inviter)).toBe(0);
    await grants.visit(inviter, NOW);
    expect(count(inviter, "invite")).toBe(1);
  });
});
