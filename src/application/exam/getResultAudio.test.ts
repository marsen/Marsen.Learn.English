import { describe, it, expect, beforeEach, vi } from "vitest";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import type { ExamSet } from "@/domain/examSet/examSet";
import {
  AUDIO_URL_LIMIT,
  RESULT_AUDIO_URL_LIMIT,
} from "@/application/examSet/getExamSetAudio";
import { InMemoryExamSetRepository } from "@/infrastructure/persistence/inMemoryExamSetRepository";
import { InMemoryAttemptRepository } from "@/infrastructure/persistence/inMemoryAttemptRepository";
import { InMemoryAudioStorage } from "@/infrastructure/storage/inMemoryAudioStorage";
import { InMemoryRateLimiter } from "@/infrastructure/limits/inMemoryRateLimiter";
import { GetAttemptAudio } from "./getAttemptAudio";
import { GetAttemptResult } from "./getAttemptResult";
import { GetResultAudio } from "./getResultAudio";

const account = (id: string, roles: Role[]): Account => ({
  id,
  email: `${id}@example.com`,
  roles,
  createdAt: new Date(),
});
const student = account("student", ["student"]);
const other = account("other", ["student"]);
const teacher = account("teacher", ["teacher"]);
const adminOnly = account("admin", ["admin"]);
const noRole = account("nobody", []);

const T0 = new Date("2026-12-01T10:00:00Z");
const BYTES = new Uint8Array([1, 2, 3]);
const SET: ExamSet = {
  setId: "s1",
  title: "T",
  topic: "t",
  questionCount: 1,
  paper: { rows: [] },
  timing: {
    totalSeconds: 60,
    events: [{ type: "turn", id: "t1", start: 3.21, end: 7.89 }],
  },
  audioKey: "s1/audio.mp3",
  aiVerdict: "pass",
  schemaMinor: 1,
  status: "approved",
  access: "public",
  uploadedBy: "admin",
  uploadedAt: new Date(T0.getTime() - 60_000),
  deletedAt: null,
  unlistedAt: null,
};
const RESULT = {
  score: 0,
  total: 1,
  results: [
    {
      questionId: "q01",
      number: 1,
      given: "",
      expected: "37",
      accepted: [],
      correct: false,
    },
  ],
};

let sets: InMemoryExamSetRepository;
let attempts: InMemoryAttemptRepository;
let storage: InMemoryAudioStorage;
let limiter: InMemoryRateLimiter;

const saveSet = (patch: Partial<ExamSet> = {}) =>
  sets.save(
    { ...SET, ...patch },
    {
      setId: SET.setId,
      answers: {},
      provenance: {},
      transcript: {
        turns: [{ id: "t1", speaker: "A", text: "It is 37." }],
        evidence: [{ questionId: "q01", turn: "t1", quote: "37" }],
      },
    },
  );

beforeEach(async () => {
  sets = new InMemoryExamSetRepository();
  attempts = new InMemoryAttemptRepository();
  storage = new InMemoryAudioStorage();
  limiter = new InMemoryRateLimiter(() => 0);
  await saveSet();
  await storage.put(SET.audioKey, BYTES, "audio/mpeg");
});

async function attemptOf(
  owner: { accountId: string } | { guestId: string },
  submitted = true,
) {
  const a = await attempts.create({
    setId: SET.setId,
    accountId: null,
    guestId: null,
    ...owner,
    startedAt: T0,
  });
  if (submitted) await attempts.submit(a.id, {}, RESULT, new Date(T0.getTime() + 60_000));
  return a.id;
}

const listen = (
  actor: Account | null,
  attemptId: string,
  guestId: string | null = null,
) =>
  new GetResultAudio(sets, attempts, storage, limiter).execute({
    actor,
    guestId,
    attemptId,
    requester: actor ? `account:${actor.id}` : `guest:${guestId}`,
  });

describe("GetResultAudio（成績頁聽答案那句，#410）", () => {
  it("應該給學生、老師自己已交卷的那一場", async () => {
    for (const actor of [student, teacher]) {
      const id = await attemptOf({ accountId: actor.id });
      expect(await listen(actor, id)).toEqual({ kind: "bytes", bytes: BYTES });
    }
  });

  it("應該不給路人，就算是自己的作答；連作答都不查", async () => {
    const id = await attemptOf({ guestId: "browser-1" });
    const find = vi.spyOn(attempts, "findById");
    expect(await listen(null, id, "browser-1")).toBeNull();
    expect(find).not.toHaveBeenCalled();
  });

  it("應該不給看不到正解的帳號（只有管理員、沒有角色）；連作答都不查", async () => {
    const find = vi.spyOn(attempts, "findById");
    for (const actor of [adminOnly, noRole]) {
      const id = await attemptOf({ accountId: actor.id });
      expect(await listen(actor, id)).toBeNull();
    }
    expect(find).not.toHaveBeenCalled();
  });

  it("應該不給別人的、路人的、不存在的作答", async () => {
    const id = await attemptOf({ accountId: student.id });
    expect(await listen(other, id)).toBeNull();
    expect(await listen(teacher, id)).toBeNull();
    const guests = await attemptOf({ guestId: "browser-1" });
    expect(await listen(student, guests, "browser-1")).toBeNull();
    expect(await listen(student, "nope")).toBeNull();
  });

  it("應該不給還沒交卷的（考試中的錄音規則不變，#289）", async () => {
    const id = await attemptOf({ accountId: student.id }, false);
    expect(await listen(student, id)).toBeNull();
  });

  it("應該在題組下架、刪除後照給（#345）", async () => {
    const id = await attemptOf({ accountId: student.id });
    await sets.setAccess(SET.setId, "unlisted", T0);
    expect(await listen(student, id)).toEqual({ kind: "bytes", bytes: BYTES });
    await sets.markDeleted(SET.setId, T0);
    expect(await sets.findById(SET.setId)).toBeNull();
    expect(await listen(student, id)).toEqual({ kind: "bytes", bytes: BYTES });
  });

  it("應該不給開始作答後被同編號覆蓋過的，和題組查不到的", async () => {
    const id = await attemptOf({ accountId: student.id });
    await saveSet({ uploadedAt: new Date(T0.getTime() + 1) });
    expect(await listen(student, id)).toBeNull();
    sets = new InMemoryExamSetRepository();
    expect(await listen(student, id)).toBeNull();
  });

  it("應該在錄音檔不在時回 null", async () => {
    const id = await attemptOf({ accountId: student.id });
    await storage.delete(SET.audioKey);
    expect(await listen(student, id)).toBeNull();
  });
});

describe("成績頁錄音的次數上限", () => {
  beforeEach(() => {
    storage.urlBase = "https://cdn.example";
  });

  it("應該 10 分鐘內給 60 次，再多回 limited", async () => {
    const id = await attemptOf({ accountId: student.id });
    for (let i = 0; i < RESULT_AUDIO_URL_LIMIT; i++)
      expect((await listen(student, id))?.kind).toBe("url");
    expect(await listen(student, id)).toEqual({ kind: "limited" });
    expect(RESULT_AUDIO_URL_LIMIT).toBe(60);
  });

  it("應該和考試分開計：成績頁用滿後，同一個人考試的錄音照拿 20 次", async () => {
    const done = await attemptOf({ accountId: student.id });
    for (let i = 0; i <= RESULT_AUDIO_URL_LIMIT; i++) await listen(student, done);
    expect(await listen(student, done)).toEqual({ kind: "limited" });

    const taking = await attemptOf({ accountId: student.id }, false);
    const exam = () =>
      new GetAttemptAudio(sets, attempts, storage, limiter, () => T0).execute({
        actor: student,
        guestId: null,
        setId: SET.setId,
        attemptId: taking,
        requester: `account:${student.id}`,
      });
    for (let i = 0; i < AUDIO_URL_LIMIT; i++) expect((await exam())?.kind).toBe("url");
    expect(await exam()).toEqual({ kind: "limited" });
    expect(AUDIO_URL_LIMIT).toBe(20);
  });
});

describe("成績頁資料裡的句子位置（#410）", () => {
  const view = (
    actor: Account | null,
    attemptId: string,
    guestId: string | null = null,
  ) => new GetAttemptResult(sets, attempts).execute({ actor, guestId, attemptId });

  it("應該給看得到正解的人那句的起訖，下架、刪除後也一樣", async () => {
    const id = await attemptOf({ accountId: student.id });
    const clip = { start: 3.21, end: 7.89 };
    expect((await view(student, id))?.results[0].evidence?.clip).toEqual(clip);
    await sets.markDeleted(SET.setId, T0);
    expect((await view(student, id))?.results[0].evidence?.clip).toEqual(clip);
  });

  it("應該不給路人、沒有看正解權限的帳號：整包資料裡沒有位置", async () => {
    const guest = await attemptOf({ guestId: "browser-1" });
    const json = JSON.stringify(await view(null, guest, "browser-1"));
    expect(json).toContain('"questionId":"q01"');
    expect(json).not.toContain("clip");
    expect(json).not.toContain("3.21");
    expect(json).not.toContain("7.89");

    const nobody = await attemptOf({ accountId: noRole.id });
    expect(JSON.stringify(await view(noRole, nobody))).not.toContain("clip");
  });
});
