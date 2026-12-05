import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import type { ExamSetSummary } from "@/domain/examSet/examSetFilter";
import type { CommandOutcome, QgWorkspace, StudioCommand } from "./ports";
import {
  GetStudioAudio,
  GetStudioSet,
  ListStudioItems,
  RunStudioCommand,
} from "./studio";

const sample = JSON.parse(
  readFileSync(
    new URL("../../../tests/fixtures/set.sample.json", import.meta.url),
    "utf8",
  ),
);
const exam = JSON.parse(
  readFileSync(
    new URL("../../../tests/fixtures/exam.sample.json", import.meta.url),
    "utf8",
  ),
);

const account = (roles: Role[]): Account => ({
  id: "00000000-0000-0000-0000-000000000001",
  email: "a@marsen.me",
  roles,
  createdAt: new Date(0),
});
const admin = account(["admin"]);

const slice = {
  id: "t1-1",
  turn: "t1",
  kind: "say",
  speaker: "A",
  voice: "breeze-x",
  engine: "breeze",
  text: "Good morning, sir.",
  key: "k1",
  start: 35.36,
  end: 37,
  long: false,
  selected: 2,
  takes: [
    {
      n: 1,
      key: "k0",
      seed: 0,
      seconds: 1.6,
      ok: true,
      why: "",
      score: 0,
      heard: "x",
      audio: true,
    },
    {
      n: 2,
      key: "k1",
      seed: 3,
      seconds: 1.5,
      ok: false,
      why: "沒念對",
      score: 0.4,
      heard: "y",
      audio: true,
    },
  ],
};

const viewJson = (over: Record<string, unknown> = {}) => ({
  format: 1,
  kind: "set",
  id: "s1-sample-0001",
  status: "voiced",
  stages: [{ stage: "speak", state: "ok", reason: "" }],
  draft: sample,
  draft_missing: null,
  bundle: { state: "stale", at: "2026-12-01T00:00:00Z", problems: [] },
  slices: [slice],
  speech_check: [],
  listen: {
    stale: true,
    audio_sha1: "x",
    wrong: [
      {
        question_id: "q03",
        question_number: 3,
        check: "L2",
        level: "warn",
        why: "還有可能的答案",
        heard_in: ["t12"],
        lines: [{ turn: "t12" }],
      },
    ],
    mismatch: [],
    unclear: [],
  },
  pace: { min_words: 5, tolerance: 0.2 },
  ...over,
});

const noSets = { listSummaries: async (): Promise<ExamSetSummary[]> => [] };

class FakeWorkspace implements QgWorkspace {
  readonly location = "/somewhere/results";
  ready = true;
  ran: StudioCommand[] = [];
  views: Record<string, unknown> = { "s1-sample-0001": viewJson() };
  outcome: CommandOutcome = { ok: true, output: "done" };
  release: (() => void) | null = null;
  async isReady() {
    return this.ready;
  }
  listing: unknown = {
    format: 1,
    items: [
      {
        kind: "set",
        id: "s1-sample-0001",
        status: "voiced",
        updated_at: null,
        slices: true,
        bundle: "none",
      },
    ],
  };
  async list() {
    return this.listing;
  }
  async view(id: string) {
    return this.views[id] ?? null;
  }
  async run(c: StudioCommand) {
    this.ran.push(c);
    if (this.release === null) return this.outcome;
    await new Promise<void>((r) => (this.release = r));
    return this.outcome;
  }
  async setAudio() {
    return new Uint8Array([1, 2, 3]);
  }
  async takeAudio() {
    return { bytes: new Uint8Array([1]), contentType: "audio/wav" as const };
  }
}

describe("工作室的兩道關卡", () => {
  it("應該在環境關卡沒過（正式環境或沒設出題資料夾）時當作不存在，連管理員也一樣", async () => {
    const r = await new ListStudioItems(null, noSets).execute({ actor: admin });
    expect(r).toEqual({ ok: false, reason: "notFound" });
  });

  it("應該先要登入，再要有工作室功能（老師、學生沒有）", async () => {
    const ws = new FakeWorkspace();
    expect(await new ListStudioItems(ws, noSets).execute({ actor: null })).toEqual({
      ok: false,
      reason: "login",
    });
    for (const role of ["teacher", "student"] as const)
      expect(
        await new ListStudioItems(ws, noSets).execute({ actor: account([role]) }),
      ).toEqual({
        ok: false,
        reason: "forbidden",
      });
  });

  it("應該在資料夾不在時明講位置，不給半套資料", async () => {
    const ws = new FakeWorkspace();
    ws.ready = false;
    expect(
      await new GetStudioSet(ws).execute({ actor: admin, id: "s1-sample-0001" }),
    ).toEqual({
      ok: false,
      reason: "missingFolder",
      location: "/somewhere/results",
    });
  });

  it("應該讓伺服器端動作和錄音也各自檢查，沒過就不執行任何指令", async () => {
    const ws = new FakeWorkspace();
    const run = new RunStudioCommand(ws);
    const audio = new GetStudioAudio(ws);
    for (const actor of [null, account(["teacher"])]) {
      expect(
        await run.execute({ actor, command: { kind: "bundle", id: "s1-sample-0001" } }),
      ).toEqual({ ok: false, reason: "denied" });
      expect(await audio.full({ actor, id: "s1-sample-0001" })).toBeNull();
      expect(
        await audio.take({ actor, id: "s1-sample-0001", slice: "t1-1", take: 1 }),
      ).toBeNull();
    }
    expect(
      await new RunStudioCommand(null).execute({
        actor: admin,
        command: { kind: "listen", id: "s1-sample-0001" },
      }),
    ).toEqual({ ok: false, reason: "denied" });
    expect(ws.ran).toEqual([]);
  });
});

describe("ListStudioItems", () => {
  it("應該只列完整考卷，用編號對上網站已上傳的，名稱、題數用網站的", async () => {
    const ws = new FakeWorkspace();
    ws.listing = {
      format: 1,
      items: [
        {
          kind: "set",
          id: "s1-sample-0001",
          status: "voiced",
          updated_at: null,
          slices: true,
          bundle: "none",
          sections: null,
        },
        {
          kind: "exam",
          id: "43452687",
          title: "Test 001",
          question_count: 40,
          status: null,
          updated_at: null,
          slices: false,
          bundle: "fresh",
          sections: [],
        },
        {
          kind: "exam",
          id: "10987537",
          title: "Test 008",
          question_count: 40,
          status: null,
          updated_at: null,
          slices: false,
          bundle: "fresh",
          sections: [],
        },
      ],
    };
    const uploadedAt = new Date("2026-12-02T05:01:57Z");
    const sets = {
      listSummaries: async () => [
        {
          setId: "43452687",
          title: "Tour Booking Form · …",
          questionCount: 40,
          status: "pending_review" as const,
          uploadedAt,
        } as ExamSetSummary,
      ],
    };
    const r = await new ListStudioItems(ws, sets).execute({ actor: admin });
    expect(r).toEqual({
      ok: true,
      exams: [
        {
          id: "43452687",
          title: "Tour Booking Form · …",
          questionCount: 40,
          site: { status: "pending_review", uploadedAt },
        },
        { id: "10987537", title: "Test 008", questionCount: 40, site: null },
      ],
    });
  });
});

describe("GetStudioSet", () => {
  it("應該把草稿做成和老師審稿頁一樣的審題資料，加上片段和問題", async () => {
    const r = await new GetStudioSet(new FakeWorkspace()).execute({
      actor: admin,
      id: "s1-sample-0001",
    });
    if (!r.ok || !r.view) throw new Error("應該拿得到");
    expect(r.view.review?.set.setId).toBe("s1-sample-0001");
    expect(r.view.review?.questions.length).toBe(sample.question_count);
    expect(r.view.review?.review).toBeNull();
    expect(r.view.audioVersion).toBe(sample.audio.sha256.slice(0, 12));
    expect(r.view.bundle.state).toBe("stale");
    expect(r.view.slices?.[0]).toMatchObject({ id: "t1-1", selected: 2 });
    expect(r.view.slices?.[0].takes.map((t) => t.outdated)).toEqual([true, false]);
    expect(r.view.listen).toMatchObject({ stale: true, wrong: [{ turns: ["t12"] }] });
    expect(r.view.pace).toEqual({ minWords: 5, tolerance: 0.2 });
  });

  it("應該也能看完整考卷（3.0）", async () => {
    const ws = new FakeWorkspace();
    ws.views["12345678"] = viewJson({
      kind: "exam",
      id: "12345678",
      draft: exam,
      slices: null,
    });
    const r = await new GetStudioSet(ws).execute({ actor: admin, id: "12345678" });
    if (!r.ok || !r.view) throw new Error("應該拿得到");
    expect(r.view.review?.fullPaper).not.toBeNull();
    expect(r.view.slices).toBeNull();
  });

  it("應該在還沒有錄音時說還沒有，不報錯", async () => {
    const ws = new FakeWorkspace();
    ws.views["s1-sample-0001"] = viewJson({
      draft: null,
      draft_missing: { code: "missing", files: ["audio/full.mp3"] },
      slices: null,
      listen: null,
    });
    const r = await new GetStudioSet(ws).execute({ actor: admin, id: "s1-sample-0001" });
    expect(r).toMatchObject({
      ok: true,
      view: { review: null, missing: { files: ["audio/full.mp3"] }, invalid: [] },
    });
  });

  it("應該在格式不對時明講哪個欄位", async () => {
    const ws = new FakeWorkspace();
    ws.views["s1-sample-0001"] = { ...viewJson(), format: 9 };
    const r = await new GetStudioSet(ws).execute({ actor: admin, id: "s1-sample-0001" });
    expect(r).toMatchObject({ ok: true, view: null, problems: [{ path: "format" }] });
    ws.views["s1-sample-0001"] = viewJson({ draft: { ...sample, title: "" } });
    const r2 = await new GetStudioSet(ws).execute({ actor: admin, id: "s1-sample-0001" });
    expect(r2).toMatchObject({
      ok: true,
      view: { review: null, invalid: [{ path: "title" }] },
    });
  });

  it("應該擋掉不是編號的東西（例如路徑）", async () => {
    const r = await new GetStudioSet(new FakeWorkspace()).execute({
      actor: admin,
      id: "../x",
    });
    expect(r).toEqual({ ok: false, reason: "noSuchSet" });
  });
});

describe("RunStudioCommand", () => {
  it("應該交給出題工具做，失敗時帶回出題工具印的原因", async () => {
    const ws = new FakeWorkspace();
    const run = new RunStudioCommand(ws);
    const c = { kind: "retake", id: "s1-sample-0001", slice: "t1-1" } as const;
    expect(await run.execute({ actor: admin, command: c })).toEqual({
      ok: true,
      output: "done",
    });
    ws.outcome = { ok: false, output: "旁白第一版不支援重錄" };
    expect(await run.execute({ actor: admin, command: c })).toEqual({
      ok: false,
      reason: "failed",
      output: "旁白第一版不支援重錄",
    });
    expect(ws.ran).toEqual([c, c]);
  });

  it("應該擋掉同一套題組同時跑兩個指令", async () => {
    const ws = new FakeWorkspace();
    const run = new RunStudioCommand(ws);
    ws.release = () => {};
    const first = run.execute({
      actor: admin,
      command: { kind: "listen", id: "s1-sample-0001" },
    });
    await Promise.resolve();
    await Promise.resolve();
    expect(run.isBusy("s1-sample-0001")).toBe(true);
    expect(
      await run.execute({
        actor: admin,
        command: { kind: "pick", id: "s1-sample-0001", slice: "t1-1", take: 1 },
      }),
    ).toEqual({ ok: false, reason: "busy" });
    ws.release?.();
    expect(await first).toEqual({ ok: true, output: "done" });
    expect(run.isBusy("s1-sample-0001")).toBe(false);
  });

  it("應該擋掉不合規的參數", async () => {
    const ws = new FakeWorkspace();
    const run = new RunStudioCommand(ws);
    for (const command of [
      { kind: "bundle", id: "../../etc" },
      { kind: "retake", id: "s1-sample-0001", slice: "t1/../x" },
      { kind: "pick", id: "s1-sample-0001", slice: "t1-1", take: 0 },
    ] as StudioCommand[])
      expect(await run.execute({ actor: admin, command })).toEqual({
        ok: false,
        reason: "badRequest",
      });
    expect(ws.ran).toEqual([]);
  });
});
