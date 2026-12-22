import { beforeEach, describe, expect, it } from "vitest";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import type { GradeResult } from "@/domain/exam/grading";
import type { ExamSet } from "@/domain/examSet/examSet";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { InMemoryAttemptRepository } from "@/infrastructure/persistence/inMemoryAttemptRepository";
import { InMemoryHoldingRepository } from "@/infrastructure/persistence/inMemoryHoldingRepository";
import { InMemoryInviteRepository } from "@/infrastructure/persistence/inMemoryInviteRepository";
import { GrantHoldings } from "./grantHoldings";
import { GetNewExams } from "./newExams";
import { PerfectGrantNotice } from "./perfectGrantNotice";
import { RewardFirstPerfect } from "./rewardFirstPerfect";

// #381 第一次交卷 100% 送 1 份考卷。作答直接寫進記憶體 repo（交卷流程本身另有測試，見 fullExamFlow.test.ts），
// reward.execute＝交卷那一刻的判定（SubmitExam 只在真的交出去時呼叫一次）；
// notice.execute＝成績頁看那次有沒有送（只讀，不補送）。

const FULL = { sections: [{ ielts_section: 1 }] };
const SINGLE = { type: "form_table", rows: [] };

let sets: ExamSet[];
let attempts: InMemoryAttemptRepository;
let holdings: InMemoryHoldingRepository;
let reward: RewardFirstPerfect;
let notice: PerfectGrantNotice;

/** 只用到 findForAttempt、list 的題組 repository（找得到已刪除的，跟正式版一樣） */
const setRepo = {
  findForAttempt: async (id: string) => sets.find((s) => s.setId === id) ?? null,
  list: async () => sets,
} as unknown as ExamSetRepository;

const addSet = (setId: string, over: Partial<ExamSet> = {}) =>
  sets.push({
    setId,
    title: setId,
    paper: FULL,
    status: "approved",
    access: "members",
    deletedAt: null,
    ...over,
  } as ExamSet);

const account = (roles: Role[], id = "a1"): Account => ({
  id,
  email: `${id}@x.test`,
  roles,
  createdAt: new Date("2026-12-01T00:00:00Z"),
});
const student = account(["student"]);

const result = (score: number, total = 40): GradeResult => ({
  score,
  total,
  results: [],
});

let clock = Date.parse("2026-12-18T12:00:00Z");
/** 交一筆作答：每筆晚一分鐘交 */
async function handIn(
  who: Account | null,
  setId: string,
  score: number,
  total = 40,
  guestId: string | null = null,
) {
  clock += 60_000;
  const a = await attempts.create({
    setId,
    accountId: who?.id ?? null,
    guestId,
    startedAt: new Date(clock - 30_000),
  });
  await attempts.submit(a.id, {}, result(score, total), new Date(clock));
  return a.id;
}

/** 交卷那一刻：寫入作答＋判定（SubmitExam 的順序） */
async function handInAndReward(who: Account, setId: string, score: number, total = 40) {
  const id = await handIn(who, setId, score, total);
  await reward.execute({ actor: who, attemptId: id });
  return id;
}

/** 成績頁：那次有沒有送 */
const seen = async (attemptId: string, who: Account | null = student) =>
  (await notice.execute({ actor: who, attemptId })).granted;

const perfectGrants = () => holdings.all().filter((h) => h.source === "perfect");

beforeEach(() => {
  sets = [];
  attempts = new InMemoryAttemptRepository();
  holdings = new InMemoryHoldingRepository({ list: async () => sets });
  reward = new RewardFirstPerfect(
    setRepo,
    attempts,
    new GrantHoldings(
      holdings,
      { signupCount: 3, inviteMax: 5 },
      new InMemoryInviteRepository(),
    ),
  );
  notice = new PerfectGrantNotice(attempts, holdings);
  addSet("full-01");
  for (const id of ["p1", "p2", "p3"]) addSet(id);
});

/** 學生要擁有才考得到：考的那份先算擁有（不然它自己也在可解鎖池裡，會被抽中） */
beforeEach(async () => {
  await holdings.grant({
    accountId: student.id,
    setId: "full-01",
    scope: "full",
    source: "legacy",
    sourceRef: null,
    acquiredAt: new Date(0),
    maxUses: null,
  });
});

describe("第一次交卷 100% 送 1 份考卷（#381）", () => {
  it("AC-1：學生第一次交完整考卷 40/40 → 交卷時從池子多 1 份，source＝perfect，成績頁知道這次有送", async () => {
    const id = await handInAndReward(student, "full-01", 40);
    const [g] = perfectGrants();
    expect(perfectGrants()).toHaveLength(1);
    expect(g).toMatchObject({ accountId: "a1", sourceRef: "set:full-01#1" });
    expect(["p1", "p2", "p3"]).toContain(g.setId);
    expect((await attempts.findById(id))?.submittedAt).toEqual(g.acquiredAt);
    expect(await seen(id)).toBe(true);
  });

  it("AC-1：送的考卷出現在新考卷通知（紅點、「新」）", async () => {
    await handInAndReward(student, "full-01", 40);
    const view = await new GetNewExams(setRepo, attempts, holdings).execute({
      actor: student,
    });
    expect(view.unseenSetIds).toEqual([perfectGrants()[0].setId]);
    expect(view.exams.map((e) => e.setId)).toEqual([perfectGrants()[0].setId]);
  });

  it("AC-3：第一次不是 100%，之後重考 100% → 不送", async () => {
    await handInAndReward(student, "full-01", 39);
    const second = await handInAndReward(student, "full-01", 40);
    expect(perfectGrants()).toEqual([]);
    expect(await seen(second)).toBe(false);
  });

  it("AC-4：同一份考卷再考 100% → 不再送；回頭看第一次的成績頁還是顯示有送", async () => {
    const first = await handInAndReward(student, "full-01", 40);
    const second = await handInAndReward(student, "full-01", 40);
    expect(perfectGrants()).toHaveLength(1);
    expect(await seen(second)).toBe(false);
    expect(await seen(first)).toBe(true);
  });

  it("AC-4：不同考卷第一次全對各送 1 份", async () => {
    addSet("full-02");
    for (const setId of ["full-01", "full-02"]) await handInAndReward(student, setId, 40);
    expect(perfectGrants().map((h) => h.sourceRef)).toEqual([
      "set:full-01#1",
      "set:full-02#1",
    ]);
  });

  it("AC-5：不到 100%、單段考卷全對 → 不送", async () => {
    addSet("single-01", { paper: SINGLE });
    const low = await handInAndReward(student, "full-01", 39);
    const single = await handInAndReward(student, "single-01", 10, 10);
    expect(perfectGrants()).toEqual([]);
    for (const id of [low, single]) expect(await seen(id)).toBe(false);
  });

  it("AC-5：老師、管理員、沒有角色的帳號全對 → 不送；老師兼學生照送", async () => {
    for (const [i, roles] of ([["teacher"], ["admin"], []] as Role[][]).entries()) {
      const who = account(roles, `x${i}`);
      const id = await handInAndReward(who, "full-01", 40);
      expect(await seen(id, who)).toBe(false);
    }
    expect(perfectGrants()).toEqual([]);
    const both = account(["teacher", "student"], "both");
    const id = await handInAndReward(both, "full-01", 40);
    expect(await seen(id, both)).toBe(true);
  });

  it("AC-5：路人全對 → 不送", async () => {
    const id = await handIn(null, "full-01", 40, 40, "guest-1");
    await reward.execute({ actor: null, attemptId: id });
    expect(perfectGrants()).toEqual([]);
    expect(await seen(id, null)).toBe(false);
  });

  it("路人全對後認領到帳號 → 不送（交卷那一刻不是學生帳號）", async () => {
    const id = await handIn(null, "full-01", 40, 40, "guest-1");
    await reward.execute({ actor: null, attemptId: id });
    await attempts.claimGuestAttempts("guest-1", student.id);
    expect(await seen(id)).toBe(false);
    expect(perfectGrants()).toEqual([]);
  });

  it("別人的作答 → 不送、不透露", async () => {
    const other = account(["student"], "other");
    const id = await handIn(other, "full-01", 40);
    await reward.execute({ actor: student, attemptId: id });
    await reward.execute({ actor: student, attemptId: "nope" });
    expect(perfectGrants()).toEqual([]);
    expect(await seen(id)).toBe(false);
    expect(await seen("nope")).toBe(false);
  });

  it("AC-6：池子空 → 不送、不報錯", async () => {
    // 唯一一份是自己考的那份，學生已經擁有：池子是空的
    sets = sets.filter((s) => s.setId === "full-01");
    const id = await handInAndReward(student, "full-01", 40);
    expect(perfectGrants()).toEqual([]);
    expect(await seen(id)).toBe(false);
  });

  it("AC-10：同一筆作答被判兩次（同時）→ 只送 1 份", async () => {
    const id = await handIn(student, "full-01", 40);
    await Promise.all([
      reward.execute({ actor: student, attemptId: id }),
      reward.execute({ actor: student, attemptId: id }),
    ]);
    expect(perfectGrants()).toHaveLength(1);
    expect(await seen(id)).toBe(true);
  });

  it("AC-11：只從可解鎖池送：公開、下架、刪除、退回、已擁有的不送", async () => {
    sets = [];
    addSet("full-01", { access: "public" });
    addSet("pub", { access: "public" });
    addSet("unlisted", { access: "unlisted" });
    addSet("deleted", { deletedAt: new Date() });
    addSet("rejected", { status: "rejected" });
    addSet("owned");
    addSet("pending", { status: "pending_review" });
    await holdings.grant({
      accountId: student.id,
      setId: "owned",
      scope: "full",
      source: "legacy",
      sourceRef: null,
      acquiredAt: new Date(0),
      maxUses: null,
    });
    // 公開考卷第一次 40/40 也送（送的那份從池子挑）
    await handInAndReward(student, "full-01", 40);
    expect(perfectGrants().map((h) => h.setId)).toEqual(["pending"]);
  });

  it("AC-12：成績頁只知道有沒有送，不知道是哪一份", async () => {
    const id = await handInAndReward(student, "full-01", 40);
    expect(Object.keys(await notice.execute({ actor: student, attemptId: id }))).toEqual([
      "granted",
    ]);
  });

  it("AC-13：不影響註冊送、每週送（交卷不會觸發它們）", async () => {
    await handInAndReward(student, "full-01", 40);
    expect(holdings.all().map((h) => h.source)).toEqual(["legacy", "perfect"]);
  });

  it("AC-8：發放丟例外 → 往外丟（SubmitExam 負責隔離），作答原封不動", async () => {
    const id = await handIn(student, "full-01", 40);
    const before = await attempts.findById(id);
    holdings.grantRandom = async () => {
      throw new Error("資料庫連不上");
    };
    await expect(reward.execute({ actor: student, attemptId: id })).rejects.toThrow(
      "資料庫連不上",
    );
    expect(await attempts.findById(id)).toEqual(before);
    expect(perfectGrants()).toEqual([]);
  });
});

describe("不補送：只在交卷那一刻判定（#381，Marsen 2026-12-19 ③）", () => {
  it("池子空時交卷沒送 → 之後新考卷上架，打開成績頁、重考全對都不補送", async () => {
    sets = sets.filter((s) => s.setId === "full-01");
    const first = await handInAndReward(student, "full-01", 40);
    expect(perfectGrants()).toEqual([]);
    addSet("new-1");
    addSet("new-2");
    expect(await seen(first)).toBe(false);
    const again = await handInAndReward(student, "full-01", 40);
    expect(await seen(again)).toBe(false);
    expect(perfectGrants()).toEqual([]);
  });

  it("非學生角色時滿分沒送 → 之後加學生角色，打開成績頁、重考全對都不補送", async () => {
    const teacher = account(["teacher"], "t1");
    const first = await handInAndReward(teacher, "full-01", 40);
    expect(perfectGrants()).toEqual([]);
    const nowStudent = account(["teacher", "student"], "t1");
    expect(await seen(first, nowStudent)).toBe(false);
    const again = await handInAndReward(nowStudent, "full-01", 40);
    expect(await seen(again, nowStudent)).toBe(false);
    expect(perfectGrants()).toEqual([]);
  });

  it("第一次交卷那一刻沒送（例如發放失敗）→ 之後打開成績頁、重考全對都永遠不送", async () => {
    const id = await handIn(student, "full-01", 40);
    const real = holdings.grantRandom.bind(holdings);
    holdings.grantRandom = async () => {
      throw new Error("資料庫連不上");
    };
    await expect(reward.execute({ actor: student, attemptId: id })).rejects.toThrow();
    holdings.grantRandom = real;
    // 成績頁只讀：開幾次都不會送
    expect(await seen(id)).toBe(false);
    expect(await seen(id)).toBe(false);
    const again = await handInAndReward(student, "full-01", 40);
    expect(await seen(again)).toBe(false);
    expect(perfectGrants()).toEqual([]);
  });
});
