import { verdictsFor } from "../../../tests/reviewVerdicts";
import { describe, it, expect, beforeEach } from "vitest";
import { readFileSync } from "node:fs";
import { UploadExamSet } from "@/application/examSet/uploadExamSet";
import { ReviewExamSet } from "@/application/examSet/reviewExamSet";
import { SetExamAccess } from "@/application/examSet/setExamAccess";
import { DeleteExamSets } from "@/application/examSet/deleteExamSets";
import { ListDeletedExamSets, ListExamSets } from "@/application/examSet/listExamSets";
import { ListAvailableExams } from "./listAvailableExams";
import { StartExam } from "./startExam";
import { OpenExam } from "./openExam";
import { SubmitExam } from "./submitExam";
import { GetAttemptAudio } from "./getAttemptAudio";
import { GetAttemptResult } from "./getAttemptResult";
import { ListMyAttempts } from "./listMyAttempts";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import { EXAM_GRACE_SECONDS } from "@/domain/exam/attempt";
import { InMemoryExamSetRepository } from "@/infrastructure/persistence/inMemoryExamSetRepository";
import { InMemoryAttemptRepository } from "@/infrastructure/persistence/inMemoryAttemptRepository";
import { InMemoryAudioStorage } from "@/infrastructure/storage/inMemoryAudioStorage";
import { InMemoryRateLimiter } from "@/infrastructure/limits/inMemoryRateLimiter";
import { NodeSha256 } from "@/infrastructure/crypto/nodeSha256";

// 副本模型（#345）：開始考了就一定考得完。母本下架、刪除都不影響考完、交卷、看成績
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
const DEADLINE_MS = T0.getTime() + (AUDIO_SECONDS + EXAM_GRACE_SECONDS) * 1000;

let sets: InMemoryExamSetRepository;
let attempts: InMemoryAttemptRepository;
let storage: InMemoryAudioStorage;
let clock: Date;
const now = () => clock;

/** 一套題的錄音（setId 不同內容就不同） */
const audioOf = (setId: string) =>
  new Uint8Array(20_000).map((_, i) => (i + setId.length) % 251);

function bundle(setId: string) {
  const b = structuredClone(fixture);
  b.set_id = setId;
  const audio = audioOf(setId);
  b.audio = { ...b.audio, bytes: audio.byteLength, sha256: sha256.hex(audio) };
  return { setJsonText: JSON.stringify(b), audio };
}

/** 上傳在開始考試之前（開始後才上傳的會被當成舊版程式的覆蓋上傳，成績卡不配題目） */
const UPLOADED_AT = new Date(T0.getTime() - 60_000);
const upload = (setId: string) =>
  new UploadExamSet(sets, storage, sha256, () => UPLOADED_AT).execute({
    actor: admin,
    ...bundle(setId),
  });

async function addSet(setId: string, access: "public" | "members") {
  const up = await upload(setId);
  if (!up.ok) throw new Error(JSON.stringify(up.problems));
  await new ReviewExamSet(sets).execute({
    actor: teacher,
    setId,
    verdicts: verdictsFor("approved"),
  });
  await new SetExamAccess(sets).execute({ actor: admin, setId, access });
}

const gid = (actor: Account | null, guestId = "browser-1") => (actor ? null : guestId);

async function start(actor: Account | null, setId: string, guestId?: string) {
  const r = await new StartExam(sets, attempts, now).execute({
    actor,
    guestId: gid(actor, guestId),
    setId,
  });
  if (!r.ok) throw new Error(r.reason);
  return r.sheet.attemptId;
}

const submit = (actor: Account | null, attemptId: string, guestId?: string) =>
  new SubmitExam(sets, attempts, now).execute({
    actor,
    guestId: gid(actor, guestId),
    attemptId,
    answers: ALL_CORRECT,
  });

const audio = (
  actor: Account | null,
  setId: string,
  attemptId: string,
  guestId?: string,
) =>
  new GetAttemptAudio(sets, attempts, storage, new InMemoryRateLimiter(), now).execute({
    actor,
    guestId: gid(actor, guestId),
    setId,
    attemptId,
    requester: null,
  });

const open = (actor: Account | null, setId: string, guestId?: string) =>
  new OpenExam(sets, attempts, now).execute({
    actor,
    guestId: gid(actor, guestId),
    setId,
  });

const remove = (setId: string) =>
  new DeleteExamSets(sets, now).execute({ actor: admin, setIds: [setId] });
const unlist = (setId: string) =>
  new SetExamAccess(sets).execute({ actor: admin, setId, access: "unlisted" });

beforeEach(async () => {
  sets = new InMemoryExamSetRepository();
  attempts = new InMemoryAttemptRepository();
  storage = new InMemoryAudioStorage();
  clock = T0;
  await addSet("s1-members", "members");
  await addSet("s1-public", "public");
});

describe("開始後母本下架或刪除：照樣考完、交卷、看成績（AC-1、AC-2）", () => {
  for (const [name, change] of [
    ["下架", unlist],
    ["刪除", remove],
  ] as const) {
    it(`應該在開始後${name}，照樣聽得到錄音、交得了卷、看得到成績`, async () => {
      const id = await start(student, "s1-members");
      await change("s1-members");
      clock = new Date(T0.getTime() + 60_000);
      expect(await audio(student, "s1-members", id)).toEqual({
        kind: "bytes",
        bytes: audioOf("s1-members"),
      });
      expect(await submit(student, id)).toEqual({
        ok: true,
        attemptId: id,
        overdue: false,
      });
      const v = await new GetAttemptResult(sets, attempts).execute({
        actor: student,
        guestId: null,
        attemptId: id,
      });
      expect(v?.score).toBe(v?.total);
      expect(v?.title).toBe(fixture.title);
      expect(v?.results.every((x) => x.prompt !== null)).toBe(true);
    });
  }

  it("應該讓路人在公開考卷刪除後照樣交卷", async () => {
    const id = await start(null, "s1-public");
    await remove("s1-public");
    expect((await submit(null, id)).ok).toBe(true);
  });

  it("應該在刪除後，考試紀錄用原標題", async () => {
    const id = await start(student, "s1-members");
    await submit(student, id);
    await remove("s1-members");
    expect(
      await new ListMyAttempts(sets, attempts, now).execute({ actor: student }),
    ).toEqual([expect.objectContaining({ attemptId: id, title: fixture.title })]);
  });
});

describe("刪除＝刪除標記（AC-3）", () => {
  it("應該從清單消失、不能再開始考，錄音檔留著（D4）", async () => {
    const key = (await sets.findById("s1-members"))!.audioKey;
    expect(await remove("s1-members")).toEqual({ ok: true, deleted: 1 });
    expect(await sets.findById("s1-members")).toBeNull();
    expect(
      (await new ListAvailableExams(sets, attempts).execute({ actor: student })).map(
        (x) => x.setId,
      ),
    ).toEqual(["s1-public"]);
    const view = await new ListExamSets(sets).execute({ actor: admin });
    expect(view?.sets.map((s) => s.setId)).toEqual(["s1-public"]);
    await expect(start(student, "s1-members")).rejects.toThrow("not_available");
    expect(await storage.get(key)).not.toBeNull();
  });

  it("應該不能再改開放對象，也不能再刪一次", async () => {
    await remove("s1-members");
    expect(
      (
        await new SetExamAccess(sets).execute({
          actor: admin,
          setId: "s1-members",
          access: "members",
        })
      ).ok,
    ).toBe(false);
    expect(await remove("s1-members")).toEqual({ ok: true, deleted: 0 });
  });

  it("應該刪除公開考卷後，路人看不到也考不到", async () => {
    await remove("s1-public");
    expect(await open(null, "s1-public")).toEqual({ ok: false, reason: "login" });
    expect(await new ListAvailableExams(sets, attempts).execute({ actor: null })).toEqual(
      [],
    );
  });
});

describe("已刪除的題組清單（D6）", () => {
  it("應該只給管理員看，刪除時間新的在前，唯讀", async () => {
    await remove("s1-members");
    clock = new Date(T0.getTime() + 60_000);
    await remove("s1-public");
    const list = await new ListDeletedExamSets(sets).execute({ actor: admin });
    expect(list?.map((s) => [s.setId, s.title, s.deletedAt])).toEqual([
      ["s1-public", fixture.title, clock],
      ["s1-members", fixture.title, T0],
    ]);
    for (const actor of [teacher, student])
      expect(await new ListDeletedExamSets(sets).execute({ actor })).toBeNull();
  });
});

describe("拿掉覆蓋上傳（D1、D2）", () => {
  it("應該擋下已經用過的編號，回 setIdTaken，原本的不動", async () => {
    const before = await sets.findById("s1-members");
    expect(await upload("s1-members")).toEqual({
      ok: false,
      problems: [{ code: "setIdTaken", setId: "s1-members" }],
    });
    expect(await sets.findById("s1-members")).toEqual(before);
  });

  it("應該連已刪除的編號也擋下", async () => {
    await remove("s1-members");
    expect(await upload("s1-members")).toEqual({
      ok: false,
      problems: [{ code: "setIdTaken", setId: "s1-members" }],
    });
    expect(await sets.findById("s1-members")).toBeNull();
  });
});

describe("考試錄音憑作答拿（D5）", () => {
  it("應該給自己還在考的那一場（帳號、路人同一個瀏覽器）", async () => {
    const mine = await start(student, "s1-members");
    expect(await audio(student, "s1-members", mine)).not.toBeNull();
    const guest = await start(null, "s1-public");
    expect(await audio(null, "s1-public", guest)).not.toBeNull();
  });

  it("應該不給別人的作答（別的帳號、別的瀏覽器、登入的人拿路人的）", async () => {
    const mine = await start(student, "s1-members");
    expect(await audio(student2, "s1-members", mine)).toBeNull();
    expect(await audio(null, "s1-members", mine)).toBeNull();
    const guest = await start(null, "s1-public");
    expect(await audio(null, "s1-public", guest, "browser-2")).toBeNull();
    expect(await audio(student, "s1-public", guest)).toBeNull();
  });

  it("應該不給編號對不上的、不存在的作答", async () => {
    const mine = await start(student, "s1-members");
    expect(await audio(student, "s1-public", mine)).toBeNull();
    expect(await audio(student, "s1-members", "nope")).toBeNull();
  });

  it("應該在交卷後、過了期限就不給", async () => {
    const done = await start(student, "s1-members");
    await submit(student, done);
    expect(await audio(student, "s1-members", done)).toBeNull();

    const late = await start(student, "s1-members");
    clock = new Date(DEADLINE_MS);
    expect(await audio(student, "s1-members", late)).not.toBeNull();
    clock = new Date(DEADLINE_MS + 1);
    expect(await audio(student, "s1-members", late)).toBeNull();
  });

  it("應該不給沒有考試權限的帳號（只有管理員角色）", async () => {
    const mine = await start(student, "s1-members");
    expect(await audio(admin, "s1-members", mine)).toBeNull();
  });
});

describe("考卷頁：不能開始，但自己還有一場在考（T7）", () => {
  it("應該在下架或刪除後，讓自己還在考的人打開（只能續交，不能開始）", async () => {
    await start(student, "s1-members");
    await unlist("s1-members");
    expect(await open(student, "s1-members")).toMatchObject({
      ok: true,
      canStart: false,
      exam: { setId: "s1-members" },
    });
    await remove("s1-members");
    expect(await open(student, "s1-members")).toMatchObject({
      ok: true,
      canStart: false,
    });
  });

  it("應該讓路人在公開考卷刪除後續交，別的瀏覽器照樣去登入", async () => {
    await start(null, "s1-public");
    await remove("s1-public");
    expect(await open(null, "s1-public")).toMatchObject({ ok: true, canStart: false });
    expect(await open(null, "s1-public", "browser-2")).toEqual({
      ok: false,
      reason: "login",
    });
  });

  it("應該對別人、已交卷、過期的一律照原本的處理（錯誤頁）", async () => {
    const notFound = { ok: false, reason: "notFound" };
    const done = await start(student, "s1-members");
    await start(student2, "s1-members");
    await submit(student, done);
    await remove("s1-members");
    expect(await open(student, "s1-members")).toEqual(notFound);

    const late = await start(student, "s1-public");
    await unlist("s1-public");
    clock = new Date(DEADLINE_MS + 1);
    expect(await open(student, "s1-public")).toEqual(notFound);
    expect(late).toBeTruthy();
  });

  it("應該在考卷還能考時照常可以開始", async () => {
    await start(student, "s1-members");
    expect(await open(student, "s1-members")).toMatchObject({ ok: true, canStart: true });
  });
});
