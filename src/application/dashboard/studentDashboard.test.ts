import { verdictsFor } from "../../../tests/reviewVerdicts";
import { describe, it, expect, beforeEach } from "vitest";
import { readFileSync } from "node:fs";
import { GetStudentDashboard } from "./studentDashboard";
import { UploadExamSet } from "@/application/examSet/uploadExamSet";
import { ReviewExamSet } from "@/application/examSet/reviewExamSet";
import { SetExamAccess } from "@/application/examSet/setExamAccess";
import { StartExam } from "@/application/exam/startExam";
import { SubmitExam } from "@/application/exam/submitExam";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import { InMemoryAttemptRepository } from "@/infrastructure/persistence/inMemoryAttemptRepository";
import { InMemoryExamSetRepository } from "@/infrastructure/persistence/inMemoryExamSetRepository";
import { InMemoryAudioStorage } from "@/infrastructure/storage/inMemoryAudioStorage";
import { NodeSha256 } from "@/infrastructure/crypto/nodeSha256";
import { InMemoryHoldingRepository } from "@/infrastructure/persistence/inMemoryHoldingRepository";
import { InMemoryInviteRepository } from "@/infrastructure/persistence/inMemoryInviteRepository";
import { GrantHoldings } from "@/application/collection/grantHoldings";

/** 下架後多久才能覆蓋（#364；正式環境由 SET_UNLIST_WAIT_SECONDS 設定） */
const UNLIST_WAIT_MS = 60 * 60 * 1000;

const sha256 = new NodeSha256();
const fixture = JSON.parse(
  readFileSync(
    new URL("../../../tests/fixtures/set.sample.json", import.meta.url),
    "utf8",
  ),
);
const ALL_CORRECT: Record<string, string> = Object.fromEntries(
  fixture.answers.answers.map((a: { question_id: string; answer: string }) => [
    a.question_id,
    String(a.answer),
  ]),
);

const account = (id: string, roles: Role[]): Account => ({
  id,
  email: `${id}@marsen.me`,
  roles,
  createdAt: new Date(),
});
const admin = account("admin", ["admin"]);
const teacher = account("teacher", ["teacher"]);
const student = account("student", ["student"]);

let sets: InMemoryExamSetRepository;
let attempts: InMemoryAttemptRepository;
let holdings: InMemoryHoldingRepository;

/** 像 migration 補發的 legacy：上線前就有的會員擁有當時考得到的 */
const ownLegacy = (accountId: string, setId: string) =>
  holdings.grant({
    accountId,
    setId,
    scope: "full",
    source: "legacy",
    sourceRef: null,
    acquiredAt: new Date(0),
    maxUses: null,
  });

/** 上傳並上架一套題；reviewed 為 false 時留在待審（上架不用等審完，#370） */
async function addListedSet(setId: string, reviewed = true) {
  const audio = new Uint8Array(20_000).map((_, i) => (i + setId.length) % 251);
  const b = structuredClone(fixture);
  b.set_id = setId;
  b.title = `Title ${setId}`;
  b.audio = { ...b.audio, bytes: audio.byteLength, sha256: sha256.hex(audio) };
  await new UploadExamSet(
    sets,
    attempts,
    new InMemoryAudioStorage(),
    sha256,
    UNLIST_WAIT_MS,
  ).execute({
    actor: admin,
    setJsonText: JSON.stringify(b),
    audio,
  });
  if (reviewed)
    await new ReviewExamSet(sets).execute({
      actor: teacher,
      setId,
      verdicts: verdictsFor("approved"),
    });
  await new SetExamAccess(sets).execute({ actor: admin, setId, access: "members" });
}

async function take(setId: string, answers: Record<string, string>) {
  const r = await new StartExam(sets, attempts, holdings).execute({
    actor: student,
    guestId: null,
    setId,
  });
  if (!r.ok) throw new Error(r.reason);
  await new SubmitExam(sets, attempts).execute({
    actor: student,
    guestId: null,
    attemptId: r.sheet.attemptId,
    answers,
  });
}

const dashboard = (actor: Account, now?: () => Date) =>
  new GetStudentDashboard(
    sets,
    attempts,
    holdings,
    new GrantHoldings(
      holdings,
      { signupCount: 3, inviteMax: 5 },
      new InMemoryInviteRepository(),
    ),
    now,
  ).execute({ actor });

beforeEach(async () => {
  sets = new InMemoryExamSetRepository();
  attempts = new InMemoryAttemptRepository();
  holdings = new InMemoryHoldingRepository(sets);
  await addListedSet("s1-a");
  await addListedSet("s1-b");
  await ownLegacy("student", "s1-a");
  await ownLegacy("student", "s1-b");
});

describe("GetStudentDashboard", () => {
  it("應該在還沒考過時推一張新考卷", async () => {
    const view = await dashboard(student);
    expect(view?.recommendation?.reason).toBe("new");
    expect(view?.notTakenCount).toBe(2);
    expect(view?.attemptCount).toBe(0);
    expect(view?.fullExams).toBeNull();
    expect(view?.sectionPractice).toBeNull();
    expect(view?.weakTraps).toEqual([]);
  });

  it("應該算出成績與最常錯的題型", async () => {
    await take("s1-a", { q01: "37" }); // 只對 1 題
    const view = await dashboard(student);
    expect(view?.recommendation).toMatchObject({ setId: "s1-b", reason: "new" });
    expect(view?.notTakenCount).toBe(1);
    expect(view?.attemptCount).toBe(1);
    expect(view?.sectionPractice).toEqual({
      count: 1,
      averagePercent: 10,
      latest: { score: 1, total: 10 },
    });
    expect(view?.fullExams).toBeNull();
    expect(view?.recent).toEqual([
      expect.objectContaining({ title: "Title s1-a", score: 1, total: 10, band: null }),
    ]);
    expect(view?.weakTraps[0]).toEqual({ trap: "similar_numbers", wrong: 3, seen: 3 });
    expect(view?.weakTraps).toHaveLength(3);
  });

  it("應該在全部考過後，推分數最低的那套再挑戰", async () => {
    await take("s1-a", { q01: "37" });
    await take("s1-b", ALL_CORRECT);
    const view = await dashboard(student);
    expect(view?.recommendation).toMatchObject({
      setId: "s1-a",
      reason: "retry",
      bestPercent: 10,
      bestBand: null,
    });
    expect(view?.notTakenCount).toBe(0);
    expect(view?.sectionPractice?.averagePercent).toBe(55);
  });

  it("應該不給沒有考試紀錄權限的人看（只有管理員角色）", async () => {
    expect(await dashboard(admin)).toBeNull();
  });
});

describe("GetStudentDashboard：要擁有＋每週送（#370）", () => {
  const tw = (iso: string) => new Date(`${iso}+08:00`);
  const NOW = tw("2026-12-16T10:00:00");
  const newbie: Account = { ...account("newbie", ["student"]), createdAt: NOW };

  it("應該只推、只算擁有的考卷", async () => {
    const someone: Account = {
      ...account("someone", ["student"]),
      createdAt: new Date(0),
    };
    await ownLegacy("someone", "s1-b");
    const view = await dashboard(someone, () => NOW);
    // 有 legacy 的不拿註冊送；每週送拿到池裡唯一沒擁有的 s1-a
    expect(view?.notTakenCount).toBe(2);
    await addListedSet("s1-c");
    const other: Account = { ...account("other", ["student"]), createdAt: NOW };
    await ownLegacy("other", "s1-c");
    const v2 = await dashboard(other, () => NOW);
    expect(v2?.notTakenCount).toBe(1);
    expect(v2?.recommendation).toMatchObject({ setId: "s1-c", reason: "new" });
  });

  it("應該在新學生第一次看總覽時就看得到註冊送的考卷", async () => {
    for (const id of ["s1-c", "s1-d", "s1-e"]) await addListedSet(id);
    const view = await dashboard(newbie, () => NOW);
    expect(view?.notTakenCount).toBe(3);
    expect(view?.recommendation?.reason).toBe("new");
  });

  it("應該在池子還有時提示下一份是下週一（台灣時間）", async () => {
    for (const id of ["s1-c", "s1-d", "s1-e"]) await addListedSet(id);
    const view = await dashboard(newbie, () => NOW);
    expect(view?.nextGrant).toEqual({ kind: "next", at: tw("2026-12-21T00:00:00") });
  });

  it("應該在擁有全部時提示已擁有全部", async () => {
    expect((await dashboard(newbie, () => NOW))?.nextGrant).toEqual({ kind: "allOwned" });
    expect((await dashboard(student, () => NOW))?.nextGrant).toEqual({
      kind: "allOwned",
    });
  });

  it("應該不給沒有學生角色的帳號提示（老師不拿每週送）", async () => {
    const view = await dashboard(teacher, () => NOW);
    expect(view?.nextGrant).toBeNull();
    expect(view?.notTakenCount).toBe(2); // 老師不用擁有就考上架的
    expect(holdings.all().filter((h) => h.accountId === "teacher")).toEqual([]);
  });

  it("應該把待審的上架考卷算進老師能考的，老師不用擁有（#377）", async () => {
    await addListedSet("s1-pending", false);
    expect((await sets.findById("s1-pending"))?.status).toBe("pending_review");
    expect((await dashboard(teacher, () => NOW))?.notTakenCount).toBe(3);
    expect(holdings.all().filter((h) => h.accountId === "teacher")).toEqual([]);
  });
});
