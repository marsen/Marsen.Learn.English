import { beforeEach, describe, expect, it } from "vitest";
import type { Account } from "@/domain/account/account";
import type { ExamSet } from "@/domain/examSet/examSet";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { InMemoryAttemptRepository } from "@/infrastructure/persistence/inMemoryAttemptRepository";
import { InMemoryHoldingRepository } from "@/infrastructure/persistence/inMemoryHoldingRepository";
import { GrantHoldings } from "./grantHoldings";
import { GetNewExams, MarkNewExamsSeen } from "./newExams";

const NOW = new Date("2026-12-15T02:00:00Z");
const student: Account = {
  id: "a1",
  email: "a1@x.test",
  roles: ["student"],
  createdAt: new Date("2026-12-15T01:00:00Z"),
};

let sets: ExamSet[];
let holdings: InMemoryHoldingRepository;
let attempts: InMemoryAttemptRepository;

const addSet = (setId: string, over: Partial<ExamSet> = {}) =>
  sets.push({
    setId,
    title: `Title ${setId}`,
    status: "approved",
    access: "members",
    deletedAt: null,
    ...over,
  } as ExamSet);

const view = () =>
  new GetNewExams(
    { list: async () => sets } as unknown as ExamSetRepository,
    attempts,
    holdings,
  ).execute({ actor: student });

const legacy = (setId: string) =>
  holdings.grant({
    accountId: student.id,
    setId,
    scope: "full",
    source: "legacy",
    sourceRef: null,
    acquiredAt: NOW,
    maxUses: null,
  });

beforeEach(async () => {
  sets = [];
  holdings = new InMemoryHoldingRepository({ list: async () => sets });
  attempts = new InMemoryAttemptRepository();
  for (const id of ["s1", "s2", "s3"]) addSet(id);
});

describe("GetNewExams", () => {
  it("應該列出註冊送的考卷，全部算還沒看過", async () => {
    await new GrantHoldings(holdings, { signupCount: 3 }).visit(student, NOW);
    const v = await view();
    expect(v.exams.map((e) => e.setId).sort()).toEqual(["s1", "s2", "s3"]);
    expect(v.exams[0].title).toMatch(/^Title s/);
    expect([...v.unseenSetIds].sort()).toEqual(["s1", "s2", "s3"]);
  });

  it("應該在看過通知之後紅點歸零，但「新」留著", async () => {
    await new GrantHoldings(holdings, { signupCount: 3 }).visit(student, NOW);
    const before = await view();
    await new MarkNewExamsSeen(holdings, () => NOW).execute({
      actor: student,
      setIds: before.unseenSetIds,
    });
    const after = await view();
    expect(after.unseenSetIds).toEqual([]);
    expect(after.exams).toHaveLength(3);
  });

  it("應該在第一次開考（還沒交卷也算）之後不再算新", async () => {
    await new GrantHoldings(holdings, { signupCount: 3 }).visit(student, NOW);
    await attempts.create({
      setId: "s2",
      accountId: student.id,
      guestId: null,
      startedAt: NOW,
    });
    const v = await view();
    expect(v.exams.map((e) => e.setId).sort()).toEqual(["s1", "s3"]);
    expect(v.unseenSetIds).not.toContain("s2");
  });

  it("應該不把 legacy 補發的算成新考卷", async () => {
    await legacy("s1");
    expect(await view()).toEqual({ exams: [], unseenSetIds: [] });
  });

  it("應該不列考不到的（老師退回、刪除）", async () => {
    await new GrantHoldings(holdings, { signupCount: 3 }).visit(student, NOW);
    sets[0].status = "rejected";
    sets[1].deletedAt = NOW;
    const v = await view();
    expect(v.exams.map((e) => e.setId)).toEqual(["s3"]);
    expect(v.unseenSetIds).toEqual(["s3"]);
  });

  it("應該只記自己的看過，別人的紅點照舊", async () => {
    const other: Account = { ...student, id: "a2", email: "a2@x.test" };
    const grants = new GrantHoldings(holdings, { signupCount: 3 });
    await grants.visit(student, NOW);
    await grants.visit(other, NOW);
    await new MarkNewExamsSeen(holdings, () => NOW).execute({
      actor: student,
      setIds: ["s1", "s2", "s3"],
    });
    const theirs = await new GetNewExams(
      { list: async () => sets } as unknown as ExamSetRepository,
      attempts,
      holdings,
    ).execute({ actor: other });
    expect(theirs.unseenSetIds).toHaveLength(3);
  });
});
