import { describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import type { CommandOutcome, QgWorkspace, StudioCommand } from "./ports";
import { GetStudioAudio, GetStudioSet, RunStudioCommand } from "./studio";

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

class FakeWorkspace implements QgWorkspace {
  readonly location = "/somewhere/results";
  ready = true;
  ran: StudioCommand[] = [];
  views: Record<string, unknown> = { "s1-sample-0001": viewJson() };
  outcome: CommandOutcome = { ok: true, output: "done" };
  /** 每一套各自的結果（沒寫就用 outcome） */
  outcomes: Record<string, CommandOutcome> = {};
  /** 題組 → 用到它的完整考卷 */
  examsOf: Record<string, string[]> = {};
  release: (() => void) | null = null;
  async examsUsing(setId: string) {
    return this.examsOf[setId] ?? [];
  }
  async isReady() {
    return this.ready;
  }
  async view(id: string) {
    return this.views[id] ?? null;
  }
  async run(c: StudioCommand) {
    this.ran.push(c);
    const outcome = this.outcomes[c.id] ?? this.outcome;
    if (this.release === null) return outcome;
    await new Promise<void>((r) => (this.release = r));
    return outcome;
  }
  async setAudio() {
    return new Uint8Array([1, 2, 3]);
  }
  async takeAudio() {
    return { bytes: new Uint8Array([1]), contentType: "audio/wav" as const };
  }
  auditions: string[] = [];
  async auditionAudio(_id: string, voice: string) {
    this.auditions.push(voice);
    return { bytes: new Uint8Array([2]), contentType: "audio/wav" as const };
  }
}

describe("工作室的兩道關卡", () => {
  it("應該在環境關卡沒過（正式環境或沒設出題資料夾）時當作不存在，連管理員也一樣", async () => {
    const r = await new GetStudioSet(null).execute({
      actor: admin,
      id: "s1-sample-0001",
    });
    expect(r).toEqual({ ok: false, reason: "notFound" });
  });

  it("應該先要登入，再要有工作室功能（老師、學生沒有）", async () => {
    const ws = new FakeWorkspace();
    expect(
      await new GetStudioSet(ws).execute({ actor: null, id: "s1-sample-0001" }),
    ).toEqual({
      ok: false,
      reason: "login",
    });
    for (const role of ["teacher", "student"] as const)
      expect(
        await new GetStudioSet(ws).execute({
          actor: account([role]),
          id: "s1-sample-0001",
        }),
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

  it("應該列出用到這套題組的完整考卷（打包時一起重組），沒有就是空的", async () => {
    const ws = new FakeWorkspace();
    const get = () =>
      new GetStudioSet(ws).execute({ actor: admin, id: "s1-sample-0001" });
    expect(await get()).toMatchObject({ ok: true, view: { exams: [] } });
    ws.examsOf["s1-sample-0001"] = ["12345678", "87654321"];
    expect(await get()).toMatchObject({
      ok: true,
      view: { exams: ["12345678", "87654321"] },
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
      exams: [],
    });
    ws.outcome = { ok: false, output: "旁白第一版不支援重錄" };
    expect(await run.execute({ actor: admin, command: c })).toEqual({
      ok: false,
      reason: "failed",
      output: "旁白第一版不支援重錄",
      exam: null,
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
    expect(await first).toEqual({ ok: true, output: "done", exams: [] });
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

describe("RunStudioCommand 打包題組時一起重組完整考卷（#372）", () => {
  const bundle = { kind: "bundle", id: "s1-sample-0001" } as const;

  it("應該先打包題組，成功後依序重組每一份用到它的完整考卷", async () => {
    const ws = new FakeWorkspace();
    ws.examsOf["s1-sample-0001"] = ["12345678", "87654321"];
    ws.outcomes = {
      "s1-sample-0001": { ok: true, output: "set ok" },
      "12345678": { ok: true, output: "exam1 ok" },
      "87654321": { ok: true, output: "exam2 ok" },
    };
    const r = await new RunStudioCommand(ws).execute({ actor: admin, command: bundle });
    expect(r).toEqual({
      ok: true,
      output: "set ok\n\nexam1 ok\n\nexam2 ok",
      exams: ["12345678", "87654321"],
    });
    expect(ws.ran).toEqual([
      bundle,
      { kind: "bundle", id: "12345678" },
      { kind: "bundle", id: "87654321" },
    ]);
  });

  it("應該在題組打包失敗時不重組完整考卷", async () => {
    const ws = new FakeWorkspace();
    ws.examsOf["s1-sample-0001"] = ["12345678"];
    ws.outcomes["s1-sample-0001"] = { ok: false, output: "還有片段沒過" };
    const r = await new RunStudioCommand(ws).execute({ actor: admin, command: bundle });
    expect(r).toEqual({
      ok: false,
      reason: "failed",
      output: "還有片段沒過",
      exam: null,
    });
    expect(ws.ran).toEqual([bundle]);
  });

  it("應該在某份完整考卷重組失敗時停下，回報是哪一份和出題工具的輸出，不假裝成功", async () => {
    const ws = new FakeWorkspace();
    ws.examsOf["s1-sample-0001"] = ["12345678", "87654321"];
    ws.outcomes["12345678"] = { ok: false, output: "第 2 段沒打包" };
    const r = await new RunStudioCommand(ws).execute({ actor: admin, command: bundle });
    expect(r).toEqual({
      ok: false,
      reason: "failed",
      output: "第 2 段沒打包",
      exam: "12345678",
    });
    expect(ws.ran.map((c) => c.id)).toEqual(["s1-sample-0001", "12345678"]);
  });

  it("應該只在打包時重組；重錄、選版、聽錄音作答不碰完整考卷", async () => {
    const ws = new FakeWorkspace();
    ws.examsOf["s1-sample-0001"] = ["12345678"];
    const run = new RunStudioCommand(ws);
    const r = await run.execute({
      actor: admin,
      command: { kind: "listen", id: "s1-sample-0001" },
    });
    expect(r).toEqual({ ok: true, output: "done", exams: [] });
    expect(ws.ran.map((c) => c.id)).toEqual(["s1-sample-0001"]);
  });

  it("應該在要一起重組的完整考卷正在跑指令時擋下，跑完後放行", async () => {
    const ws = new FakeWorkspace();
    ws.examsOf["s1-sample-0001"] = ["12345678"];
    const run = new RunStudioCommand(ws);
    ws.release = () => {};
    const first = run.execute({
      actor: admin,
      command: { kind: "bundle", id: "12345678" },
    });
    await vi.waitFor(() => expect(ws.ran.length).toBe(1));
    expect(run.isBusy("12345678")).toBe(true);
    expect(await run.execute({ actor: admin, command: bundle })).toEqual({
      ok: false,
      reason: "busy",
    });
    ws.release?.();
    await first;
    ws.release = null;
    expect(run.isBusy("12345678")).toBe(false);
    expect(await run.execute({ actor: admin, command: bundle })).toMatchObject({
      ok: true,
      exams: ["12345678"],
    });
  });
});

describe("整個角色換聲音（#327）", () => {
  const role = {
    section: null,
    role: "B",
    speller: true,
    voice: {
      id: "higgs-us-m-old-3",
      engine: "higgs",
      accent: "en-US",
      gender: "m",
      age: "old",
    },
    candidates: [
      {
        id: "breeze-us-m-old-1",
        engine: "breeze",
        accent: "en-US",
        can_spell: true,
        spell_checked: true,
        current: false,
        todo: 42,
        audition: true,
      },
      {
        id: "higgs-us-m-old-3",
        engine: "higgs",
        can_spell: true,
        spell_checked: false,
        current: true,
        todo: 0,
        audition: false,
      },
    ],
  };

  it("應該讀出每個角色現在的聲音、能換的聲音；舊版出題工具沒有 roles 是 null", async () => {
    const ws = new FakeWorkspace();
    ws.views["s1-sample-0001"] = viewJson({ roles: [role] });
    const r = await new GetStudioSet(ws).execute({ actor: admin, id: "s1-sample-0001" });
    if (!r.ok || !r.view) throw new Error("應該拿得到");
    expect(r.view.roles).toEqual([
      {
        section: null,
        role: "B",
        speller: true,
        voice: {
          id: "higgs-us-m-old-3",
          engine: "higgs",
          accent: "en-US",
          gender: "m",
          age: "old",
        },
        candidates: [
          {
            id: "breeze-us-m-old-1",
            engine: "breeze",
            canSpell: true,
            spellChecked: true,
            current: false,
            toRecord: 42,
            audition: true,
          },
          {
            id: "higgs-us-m-old-3",
            engine: "higgs",
            canSpell: true,
            spellChecked: false,
            current: true,
            toRecord: 0,
            audition: false,
          },
        ],
      },
    ]);
    const old = await new GetStudioSet(new FakeWorkspace()).execute({
      actor: admin,
      id: "s1-sample-0001",
    });
    expect(old.ok && old.view?.roles).toBeNull();
  });

  it("應該把試聽、換上交給出題工具，角色、聲音、段不對的擋下", async () => {
    const ws = new FakeWorkspace();
    const run = new RunStudioCommand(ws);
    const ok = {
      kind: "revoice",
      id: "s1-sample-0001",
      section: null,
      role: "A",
      voice: "breeze-gb-m-middle-1",
    } as const;
    expect(await run.execute({ actor: admin, command: ok })).toMatchObject({ ok: true });
    const audition = { ...ok, kind: "audition", section: 2 } as const;
    expect(await run.execute({ actor: admin, command: audition })).toMatchObject({
      ok: true,
    });
    for (const command of [
      { ...ok, role: "C" },
      { ...ok, voice: "../secret" },
      { ...ok, voice: "BM_George" },
      { ...ok, section: 5 },
      { ...ok, section: 1.5 },
    ] as unknown as StudioCommand[])
      expect(await run.execute({ actor: admin, command })).toEqual({
        ok: false,
        reason: "badRequest",
      });
    expect(ws.ran).toEqual([ok, audition]);
  });

  it("應該讓試聽錄音也過兩道關卡、參數不對就沒有", async () => {
    const ws = new FakeWorkspace();
    const audio = new GetStudioAudio(ws);
    expect(
      await audio.audition({ actor: admin, id: "12345678", voice: "s2-breeze-x" }),
    ).not.toBeNull();
    expect(
      await audio.audition({ actor: null, id: "12345678", voice: "s2-breeze-x" }),
    ).toBeNull();
    expect(
      await audio.audition({ actor: admin, id: "12345678", voice: "../x" }),
    ).toBeNull();
    expect(ws.auditions).toEqual(["s2-breeze-x"]);
  });
});
