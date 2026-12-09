import { describe, it, expect } from "vitest";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import type { Attempt } from "./attempt";
import { activitySince, ownerKey, weeklyActivity } from "./weeklyActivity";

const NOW = new Date("2026-12-09T12:00:00Z");
const HOUR = 60 * 60 * 1000;
const ago = (hours: number) => new Date(NOW.getTime() - hours * HOUR);

let seq = 0;
const attempt = (
  owner: { accountId?: string | null; guestId?: string | null },
  startedAt: Date,
  submittedAt: Date | null = null,
): Attempt => ({
  id: `t${++seq}`,
  setId: "s1",
  accountId: owner.accountId ?? null,
  guestId: owner.guestId ?? null,
  answers: null,
  result: null,
  startedAt,
  submittedAt,
});

const account = (id: string, roles: Role[], createdAt: Date): Account => ({
  id,
  email: `${id}@example.com`,
  roles,
  createdAt,
});

const run = (
  recent: Attempt[],
  opts: { ownersBefore?: Attempt[]; accounts?: Account[] } = {},
) =>
  weeklyActivity({
    now: NOW,
    recent,
    ownersBefore: opts.ownersBefore ?? [],
    accounts: opts.accounts ?? [],
  });

describe("activitySince", () => {
  it("應該是現在往回 7×24 小時", () => {
    expect(activitySince(NOW)).toEqual(new Date("2026-12-02T12:00:00Z"));
  });
});

describe("ownerKey", () => {
  it("應該有帳號看帳號、沒帳號看瀏覽器識別，都沒有是 null", () => {
    expect(ownerKey({ accountId: "a", guestId: null })).toBe("a:a");
    expect(ownerKey({ accountId: null, guestId: "g" })).toBe("g:g");
    expect(ownerKey({ accountId: null, guestId: null })).toBeNull();
  });
});

describe("weeklyActivity", () => {
  it("應該算人不算次：同一個人考三次只算一人", () => {
    const r = run([
      attempt({ accountId: "s" }, ago(1)),
      attempt({ accountId: "s" }, ago(2)),
      attempt({ accountId: "s" }, ago(3)),
    ]);
    expect(r.started).toBe(1);
  });

  it("應該把路人算進去，不同瀏覽器是不同人", () => {
    const r = run([
      attempt({ guestId: "g1" }, ago(1)),
      attempt({ guestId: "g2" }, ago(1)),
    ]);
    expect(r.started).toBe(2);
  });

  it("應該不算剛好超過 7×24 小時以前開始的作答", () => {
    const r = run([
      attempt({ accountId: "in" }, ago(7 * 24)),
      attempt({ accountId: "out" }, new Date(ago(7 * 24).getTime() - 1)),
    ]);
    expect(r.started).toBe(1);
  });

  it("應該算期間內交卷的人，含期間前開始、期間內交卷的", () => {
    const r = run([
      attempt({ accountId: "a" }, ago(200), ago(1)),
      attempt({ accountId: "b" }, ago(2)),
    ]);
    expect(r.submitted).toBe(1);
    expect(r.started).toBe(1);
  });

  it("應該把期間內考了這輩子第 2 次以上的人算成第二次考", () => {
    const r = run(
      [
        // 期間前考過、期間內再考
        attempt({ accountId: "old" }, ago(1)),
        // 期間內考兩次
        attempt({ guestId: "twice" }, ago(10)),
        attempt({ guestId: "twice" }, ago(5)),
        // 期間內第一次考
        attempt({ accountId: "new" }, ago(3)),
        // 期間前開始、期間內交卷、之後再考
        attempt({ accountId: "late" }, ago(300), ago(2)),
        attempt({ accountId: "late" }, ago(1)),
      ],
      { ownersBefore: [attempt({ accountId: "old" }, ago(500))] },
    );
    expect(r.returning).toBe(3);
    expect(r.started).toBe(4);
  });

  it("應該排除有管理員或老師身分的帳號", () => {
    const accounts = [
      account("admin", ["admin"], ago(1)),
      account("teacher", ["teacher", "student"], ago(1)),
      account("student", ["student"], ago(1)),
    ];
    const r = run(
      [
        attempt({ accountId: "admin" }, ago(1), ago(1)),
        attempt({ accountId: "teacher" }, ago(1), ago(1)),
        attempt({ accountId: "student" }, ago(1), ago(1)),
      ],
      { accounts },
    );
    expect(r).toEqual({ started: 1, submitted: 1, registered: 1, returning: 0 });
  });

  it("應該算近 7 天註冊的帳號", () => {
    const r = run([], {
      accounts: [
        account("new", [], ago(1)),
        account("old", ["student"], ago(7 * 24 + 1)),
      ],
    });
    expect(r.registered).toBe(1);
  });

  it("應該不算帳號被刪掉、兩個識別都沒有的作答", () => {
    expect(run([attempt({}, ago(1), ago(1))])).toEqual({
      started: 0,
      submitted: 0,
      registered: 0,
      returning: 0,
    });
  });
});
