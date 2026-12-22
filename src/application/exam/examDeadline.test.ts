import { verdictsFor } from "../../../tests/reviewVerdicts";
import { describe, it, expect, beforeEach, vi } from "vitest";
import { readFileSync } from "node:fs";
import { UploadExamSet } from "@/application/examSet/uploadExamSet";
import { ReviewExamSet } from "@/application/examSet/reviewExamSet";
import { SetExamAccess } from "@/application/examSet/setExamAccess";
import { GetStudentDashboard } from "@/application/dashboard/studentDashboard";
import { StartExam } from "./startExam";
import { SubmitExam } from "./submitExam";
import { ListMyAttempts } from "./listMyAttempts";
import { SettleOverdueAttempts } from "./settleOverdueAttempts";
import { SettleAttemptOnView } from "./settleAttemptOnView";
import { ClaimGuestAttempts } from "./claimGuestAttempts";
import { GetAttemptResult } from "./getAttemptResult";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import { EXAM_GRACE_SECONDS, examDeadline } from "@/domain/exam/attempt";
import { InMemoryExamSetRepository } from "@/infrastructure/persistence/inMemoryExamSetRepository";
import { InMemoryAttemptRepository } from "@/infrastructure/persistence/inMemoryAttemptRepository";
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
const AUDIO_SECONDS: number = fixture.timing.total_seconds;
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
const student2 = account("student2", ["student"]);

const T0 = new Date("2026-12-01T10:00:00Z");
/** 期限：開始時間＋錄音長度＋緩衝 */
const DEADLINE = new Date(T0.getTime() + (AUDIO_SECONDS + EXAM_GRACE_SECONDS) * 1000);
const later = (ms: number) => new Date(T0.getTime() + ms);
const MINUTE = 60_000;
const DAY = 24 * 60 * MINUTE;

let sets: InMemoryExamSetRepository;
let attempts: InMemoryAttemptRepository;
let holdings: InMemoryHoldingRepository;
/** 假時鐘：測試裡隨意撥 */
let clock: Date;
const now = () => clock;

async function addSet(setId: string, access: "public" | "members") {
  const audio = new Uint8Array(20_000).map((_, i) => (i + setId.length) % 251);
  const b = structuredClone(fixture);
  b.set_id = setId;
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
  await new ReviewExamSet(sets).execute({
    actor: teacher,
    setId,
    verdicts: verdictsFor("approved"),
  });
  await new SetExamAccess(sets).execute({ actor: admin, setId, access });
}

const owner = (actor: Account | null, guestId: string | null) =>
  actor ? { actor, guestId: null } : { actor, guestId };

async function start(actor: Account | null, setId: string, guestId = "browser-1") {
  const r = await new StartExam(sets, attempts, holdings, now).execute({
    ...owner(actor, guestId),
    setId,
  });
  if (!r.ok) throw new Error(r.reason);
  return r.sheet.attemptId;
}

const submit = (
  actor: Account | null,
  attemptId: string,
  answers: Record<string, string>,
  guestId = "browser-1",
) =>
  new SubmitExam(sets, attempts, now).execute({
    ...owner(actor, guestId),
    attemptId,
    answers,
  });

const history = (actor: Account) =>
  new ListMyAttempts(sets, attempts, now).execute({ actor });

beforeEach(async () => {
  sets = new InMemoryExamSetRepository();
  attempts = new InMemoryAttemptRepository();
  holdings = new InMemoryHoldingRepository(sets);
  await addSet("s1-members", "members");
  await addSet("s1-public", "public");
  // 學生擁有上架的考卷（#370 起要擁有才能考；像 migration 補發的 legacy）
  for (const accountId of ["student", "student2"])
    await holdings.grant({
      accountId,
      setId: "s1-members",
      scope: "full",
      source: "legacy",
      sourceRef: null,
      acquiredAt: T0,
      maxUses: null,
    });
  clock = T0;
});

describe("交卷期限", () => {
  it("應該用題組錄音長度算期限（開始時間＋錄音長度＋緩衝）", () => {
    expect(examDeadline(T0, AUDIO_SECONDS)).toEqual(DEADLINE);
  });
});

describe("SubmitExam：期限內交卷（AC-1）", () => {
  it("應該在期限內回來時，用送來的答案交卷，交卷時間是現在", async () => {
    const id = await start(student, "s1-members");
    clock = later(15 * MINUTE);
    expect(await submit(student, id, ALL_CORRECT)).toEqual({
      ok: true,
      attemptId: id,
      overdue: false,
    });
    const saved = await attempts.findById(id);
    expect(saved?.result?.score).toBe(saved?.result?.total);
    expect(saved?.submittedAt).toEqual(clock);
  });

  it("應該在剛好到期限時還算期限內", async () => {
    const id = await start(student, "s1-members");
    clock = DEADLINE;
    const r = await submit(student, id, ALL_CORRECT);
    expect(r.ok && r.overdue).toBe(false);
    expect((await attempts.findById(id))?.result?.score).toBeGreaterThan(0);
  });
});

describe("SubmitExam：錄音長度不是正數（舊資料）", () => {
  it("應該不套期限，照常用送來的答案交卷", async () => {
    const id = await start(student, "s1-members");
    const set = (await sets.findById("s1-members"))!;
    sets.putForTest(
      { ...set, timing: { ...set.timing, totalSeconds: 0 } },
      sets.privateOf("s1-members")!,
    );
    clock = later(3 * DAY);
    const r = await submit(student, id, ALL_CORRECT);
    expect(r.ok && r.overdue).toBe(false);
    const saved = await attempts.findById(id);
    expect(saved?.result?.score).toBe(saved?.result?.total);
    expect(saved?.submittedAt).toEqual(clock);
  });
});

describe("SubmitExam：超過期限才交（AC-2）", () => {
  it("應該不用送來的答案，記成白卷 0 分，交卷時間是期限時間", async () => {
    const id = await start(student, "s1-members");
    clock = later(3 * DAY);
    expect(await submit(student, id, ALL_CORRECT)).toEqual({
      ok: true,
      attemptId: id,
      overdue: true,
    });
    const saved = await attempts.findById(id);
    expect(saved?.result?.score).toBe(0);
    expect(saved?.result?.total).toBe(fixture.answers.answers.length);
    expect(Object.values(saved?.answers ?? {}).every((a) => a === "")).toBe(true);
    expect(saved?.submittedAt).toEqual(DEADLINE);
  });

  it("應該在期限過了 1 毫秒就算超時", async () => {
    const id = await start(student, "s1-members");
    clock = new Date(DEADLINE.getTime() + 1);
    const r = await submit(student, id, ALL_CORRECT);
    expect(r.ok && r.overdue).toBe(true);
  });
});

describe("沒回來的作答：讀到時結算成白卷（AC-3）", () => {
  it("應該在學生開新考試時，把過期沒交的作答結算成白卷 0 分，交卷時間是期限時間", async () => {
    const left = await start(student, "s1-members");
    clock = later(2 * DAY);
    const fresh = await start(student, "s1-public");
    const saved = await attempts.findById(left);
    expect(saved?.result?.score).toBe(0);
    expect(saved?.submittedAt).toEqual(DEADLINE);
    // 新開的這次還沒交
    expect((await attempts.findById(fresh))?.submittedAt).toBeNull();
  });

  it("應該在看考試紀錄時結算，紀錄裡多一筆 0 分", async () => {
    const left = await start(student, "s1-members");
    clock = later(DAY);
    expect(await history(student)).toEqual([
      expect.objectContaining({ attemptId: left, score: 0, submittedAt: DEADLINE }),
    ]);
  });

  it("應該在看學生總覽時也結算，和考試紀錄一致", async () => {
    await start(student, "s1-members");
    clock = later(DAY);
    const v = await new GetStudentDashboard(
      sets,
      attempts,
      holdings,
      new GrantHoldings(
        holdings,
        { signupCount: 3, inviteMax: 5 },
        new InMemoryInviteRepository(),
      ),
      now,
    ).execute({
      actor: student,
    });
    expect(v?.attemptCount).toBe(1);
    expect(v?.sectionPractice?.averagePercent).toBe(0);
  });

  it("應該不動還沒過期的作答", async () => {
    const running = await start(student, "s1-members");
    clock = later(5 * MINUTE);
    expect(await history(student)).toEqual([]);
    expect((await attempts.findById(running))?.submittedAt).toBeNull();
  });

  it("應該只結算自己的，別人的過期作答不動", async () => {
    const others = await start(student2, "s1-members");
    clock = later(DAY);
    await history(student);
    await start(student, "s1-public");
    expect((await attempts.findById(others))?.submittedAt).toBeNull();
  });

  it("應該在路人開新考試時，結算同一個瀏覽器過期的作答，別的瀏覽器不動", async () => {
    const mine = await start(null, "s1-public", "browser-A");
    const otherBrowser = await start(null, "s1-public", "browser-B");
    clock = later(DAY);
    await start(null, "s1-public", "browser-A");
    expect((await attempts.findById(mine))?.result?.score).toBe(0);
    expect((await attempts.findById(otherBrowser))?.submittedAt).toBeNull();
  });

  it("應該照樣結算題組已刪除（刪除標記）的作答（#345）", async () => {
    const left = await start(student, "s1-members");
    await sets.markDeleted("s1-members", clock);
    clock = later(DAY);
    await start(student, "s1-public");
    const saved = await attempts.findById(left);
    expect(saved?.result?.score).toBe(0);
    expect(saved?.submittedAt).toEqual(DEADLINE);
  });

  it("應該跳過資料庫裡真的沒有題組的作答（舊版程式真刪的，沒有錄音長度可算），不擋開新考試", async () => {
    const left = await start(student, "s1-members");
    sets.removeForTest("s1-members");
    clock = later(DAY);
    await start(student, "s1-public");
    expect((await attempts.findById(left))?.submittedAt).toBeNull();
  });

  it("應該跳過答案卡無法批改的作答（記 log），其他照常結算", async () => {
    const broken = await start(student, "s1-members");
    const ok = await start(student, "s1-public");
    sets.putForTest((await sets.findById("s1-members"))!, {
      ...sets.privateOf("s1-members")!,
      answers: {},
    });
    clock = later(DAY);
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    try {
      expect(await history(student)).toEqual([
        expect.objectContaining({ attemptId: ok, score: 0 }),
      ]);
      expect(log).toHaveBeenCalledWith(expect.stringContaining(broken));
    } finally {
      log.mockRestore();
    }
    expect((await attempts.findById(broken))?.submittedAt).toBeNull();
  });

  it("應該讓結算過的作答不能再交", async () => {
    const left = await start(student, "s1-members");
    clock = later(DAY);
    expect(
      await new SettleOverdueAttempts(sets, attempts, now).execute({
        accountId: "student",
        guestId: null,
      }),
    ).toBe(1);
    expect(await submit(student, left, ALL_CORRECT)).toEqual({
      ok: false,
      reason: "already_submitted",
    });
  });
});

describe("打開成績頁：自己還沒交卷的作答（#344）", () => {
  const view = (actor: Account | null, attemptId: string, guestId = "browser-1") =>
    new SettleAttemptOnView(sets, attempts, now).execute({
      ...owner(actor, guestId),
      attemptId,
    });
  const result = (actor: Account | null, attemptId: string, guestId = "browser-1") =>
    new GetAttemptResult(sets, attempts).execute({ ...owner(actor, guestId), attemptId });
  /** 路人在 browser-1 開考後離開，登入成 student 把作答認領過來 */
  async function leftThenLogin() {
    const id = await start(null, "s1-public");
    await new ClaimGuestAttempts(attempts, new InMemoryHoldingRepository()).execute({
      accountId: "student",
      guestIds: ["browser-1"],
    });
    return id;
  }

  it("應該在期限內帶回考試頁（由瀏覽器用暫存的答案交卷），作答不動", async () => {
    const id = await leftThenLogin();
    clock = DEADLINE;
    expect(await view(student, id)).toEqual({ kind: "resume", setId: "s1-public" });
    expect((await attempts.findById(id))?.submittedAt).toBeNull();
  });

  it("應該讓登入後的續交用暫存答案照常計分（期限內）", async () => {
    const id = await leftThenLogin();
    clock = later(MINUTE);
    const r = await submit(student, id, ALL_CORRECT);
    expect(r).toEqual({ ok: true, attemptId: id, overdue: false });
    expect(await view(student, id)).toEqual({ kind: "result", late: false });
    expect((await result(student, id))?.score).toBe((await result(student, id))?.total);
  });

  it("應該在過期時當場結算成白卷 0 分，交卷時間是期限時間，照樣看得到成績", async () => {
    const id = await leftThenLogin();
    clock = later(DEADLINE.getTime() - T0.getTime() + 1);
    expect(await view(student, id)).toEqual({ kind: "result", late: true });
    const saved = await attempts.findById(id);
    expect(saved?.result?.score).toBe(0);
    expect(saved?.submittedAt).toEqual(DEADLINE);
    expect((await result(student, id))?.score).toBe(0);
    // 再打開一次：已經交過，不再說是這次結算的
    expect(await view(student, id)).toEqual({ kind: "result", late: false });
  });

  it("應該對已交卷的作答直接看成績", async () => {
    const id = await start(student, "s1-public");
    await submit(student, id, ALL_CORRECT);
    expect(await view(student, id)).toEqual({ kind: "result", late: false });
  });

  it("應該對不存在、別人的作答回一樣的找不到，也不結算別人的作答", async () => {
    const mine = await start(student, "s1-public");
    clock = later(DAY);
    expect(await view(student2, mine)).toEqual({ kind: "notFound" });
    expect(await view(student, "no-such-attempt")).toEqual({ kind: "notFound" });
    expect((await attempts.findById(mine))?.submittedAt).toBeNull();
  });

  it("應該擋下別的瀏覽器的路人、以及認領後的路人身分", async () => {
    const guestAttempt = await start(null, "s1-public");
    expect(await view(null, guestAttempt, "browser-2")).toEqual({ kind: "notFound" });
    expect(await view(null, guestAttempt)).toEqual({
      kind: "resume",
      setId: "s1-public",
    });
    await new ClaimGuestAttempts(attempts, new InMemoryHoldingRepository()).execute({
      accountId: "student",
      guestIds: ["browser-1"],
    });
    expect(await view(null, guestAttempt)).toEqual({ kind: "notFound" });
  });

  it("應該對沒有看成績權限的帳號（只有管理員角色）回找不到", async () => {
    const id = await start(student, "s1-public");
    expect(await view(admin, id)).toEqual({ kind: "notFound" });
  });

  it("應該在題組已刪除（刪除標記）時照樣結算並看得到成績（#345）", async () => {
    const id = await leftThenLogin();
    await sets.markDeleted("s1-public", clock);
    clock = later(DAY);
    expect(await view(student, id)).toEqual({ kind: "result", late: true });
    expect((await result(student, id))?.score).toBe(0);
  });

  it("應該在資料庫裡真的沒有題組時不結算（舊版程式真刪的，成績頁照看不到處理）", async () => {
    const id = await leftThenLogin();
    sets.removeForTest("s1-public");
    clock = later(DAY);
    expect(await view(student, id)).toEqual({ kind: "result", late: false });
    expect((await attempts.findById(id))?.submittedAt).toBeNull();
    expect(await result(student, id)).toBeNull();
  });
});
