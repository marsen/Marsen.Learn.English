import { beforeEach, describe, expect, it } from "vitest";
import { SetExamAccess } from "./setExamAccess";
import { GetTrialExam } from "@/application/exam/getTrialExam";
import type { Account } from "@/domain/account/account";
import type { ExamSet } from "@/domain/examSet/examSet";
import { InMemoryExamSetRepository } from "@/infrastructure/persistence/inMemoryExamSetRepository";

const admin: Account = {
  id: "00000000-0000-0000-0000-000000000001",
  email: "admin@marsen.me",
  roles: ["admin"],
  createdAt: new Date(),
};

function examSet(setId: string, over: Partial<ExamSet> = {}): ExamSet {
  return {
    setId,
    title: `Title ${setId}`,
    topic: "topic",
    questionCount: 10,
    paper: {},
    timing: { totalSeconds: 0, events: [] },
    audioKey: `${setId}.mp3`,
    aiVerdict: "pass",
    schemaMinor: 0,
    status: "pending_review",
    access: "unlisted",
    uploadedBy: admin.id,
    uploadedAt: new Date("2026-10-01T00:00:00Z"),
    deletedAt: null,
    unlistedAt: null,
    ...over,
  };
}

let sets: InMemoryExamSetRepository;
let clock: Date;
const setAccess = (setId: string, access: string) =>
  new SetExamAccess(sets, () => clock).execute({ actor: admin, setId, access });
const trial = () => new GetTrialExam(sets).execute();
const accessOf = async (setId: string) => (await sets.findById(setId))?.access;

beforeEach(async () => {
  clock = new Date("2026-12-11T10:00:00Z");
  sets = new InMemoryExamSetRepository();
  for (const s of [examSet("A"), examSet("B"), examSet("C", { access: "members" })])
    await sets.save(s, { setId: s.setId, answers: {}, provenance: {}, transcript: null });
});

describe("公開考卷全站只有一張", () => {
  it("應該在沒有公開考卷時，免費試卷是 null", async () => {
    expect(await trial()).toBeNull();
  });

  it("應該讓待審的題組也能設成公開，並成為免費試卷", async () => {
    expect(await setAccess("A", "public")).toEqual({ ok: true });
    expect(await trial()).toEqual({ setId: "A" });
  });

  it("應該在設另一張為公開時，把原本公開的改成上架", async () => {
    await setAccess("A", "public");
    await setAccess("B", "public");
    expect(await accessOf("A")).toBe("members");
    expect(await accessOf("B")).toBe("public");
    expect(await accessOf("C")).toBe("members");
    expect(await trial()).toEqual({ setId: "B" });
  });

  it("應該在公開的改成下架後，沒有免費試卷", async () => {
    await setAccess("A", "public");
    await setAccess("A", "unlisted");
    expect(await trial()).toBeNull();
  });
});

describe("下架時間（#364）", () => {
  const unlistedAtOf = async (setId: string) => (await sets.findById(setId))?.unlistedAt;

  it("應該在從上架改成下架時記下現在", async () => {
    await setAccess("C", "unlisted");
    expect(await unlistedAtOf("C")).toEqual(clock);
  });

  it("應該在已經是下架時重送下架，不重新計時", async () => {
    await setAccess("C", "unlisted");
    const first = clock;
    clock = new Date(first.getTime() + 30 * 60_000);
    await setAccess("C", "unlisted");
    expect(await unlistedAtOf("C")).toEqual(first);
  });

  it("應該在改回上架、公開時清掉下架時間，再下架重新計時", async () => {
    await setAccess("C", "unlisted");
    await setAccess("C", "members");
    expect(await unlistedAtOf("C")).toBeNull();
    clock = new Date(clock.getTime() + 60_000);
    await setAccess("C", "unlisted");
    expect(await unlistedAtOf("C")).toEqual(clock);
  });

  it("應該讓新上傳的下架題組（沒記到下架時間）設成下架時仍是 null", async () => {
    await setAccess("A", "unlisted");
    expect(await unlistedAtOf("A")).toBeNull();
  });
});
