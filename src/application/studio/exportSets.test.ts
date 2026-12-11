import { describe, expect, it } from "vitest";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import type { QgWorkspace, SetExporter } from "./ports";
import { EXPORT_MAX, ExportStudioSets } from "./exportSets";

const account = (roles: Role[]): Account => ({
  id: "00000000-0000-0000-0000-000000000001",
  email: "a@marsen.me",
  roles,
  createdAt: new Date(0),
});
const admin = account(["admin"]);

type State = "none" | "fresh" | "stale" | "exam_only";

/** 出題資料夾：每套的打包狀態；有成品的才有檔案 */
function workspace(
  sets: Record<string, State>,
  missingFiles: string[] = [],
): QgWorkspace {
  return {
    location: "/qg/results",
    isReady: async () => true,
    view: async (id) =>
      id in sets ? { format: 1, kind: "set", id, bundle: { state: sets[id] } } : null,
    run: async () => ({ ok: true, output: "" }),
    setAudio: async () => null,
    takeAudio: async () => null,
    bundleFiles: async (id) =>
      id in sets && !missingFiles.includes(id)
        ? [`/qg/results/out/${id}/set.json`, `/qg/results/out/${id}/audio.mp3`]
        : null,
  };
}

/** 記下做了什麼的目的地 */
function exporter(opts: { ready?: boolean; opens?: boolean } = {}) {
  const log: string[] = [];
  const e: SetExporter = {
    location: "/Users/me/Downloads",
    isReady: async () => opts.ready ?? true,
    makeFolder: async (name) => {
      log.push(`mkdir ${name}`);
      return `/Users/me/Downloads/${name}`;
    },
    copy: async (files, folder, sub) => {
      log.push(`copy ${files.join(",")} → ${folder}/${sub}`);
    },
    reveal: async (folder) => {
      log.push(`open ${folder}`);
      return opts.opens ?? true;
    },
  };
  return { e, log };
}

const now = () => new Date(2026, 11, 11, 15, 30, 45);

describe("匯出到資料夾（#328）", () => {
  it("勾選的都是最新的成品：開一個 qg-upload-<時間> 資料夾，一套一個子資料夾，並在 Finder 打開", async () => {
    const { e, log } = exporter();
    const ws = workspace({ "s1-bike-0001": "fresh", "10987537": "fresh" });
    const r = await new ExportStudioSets(ws, e, now).execute({
      actor: admin,
      ids: ["s1-bike-0001", "10987537"],
    });
    expect(r).toEqual({
      ok: true,
      folder: "/Users/me/Downloads/qg-upload-20261211-153045",
      count: 2,
      opened: true,
    });
    expect(log).toEqual([
      "mkdir qg-upload-20261211-153045",
      "copy /qg/results/out/s1-bike-0001/set.json,/qg/results/out/s1-bike-0001/audio.mp3 → /Users/me/Downloads/qg-upload-20261211-153045/s1-bike-0001",
      "copy /qg/results/out/10987537/set.json,/qg/results/out/10987537/audio.mp3 → /Users/me/Downloads/qg-upload-20261211-153045/10987537",
      "open /Users/me/Downloads/qg-upload-20261211-153045",
    ]);
  });

  it("同一套勾兩次只匯出一次", async () => {
    const { e } = exporter();
    const r = await new ExportStudioSets(workspace({ a1: "fresh" }), e, now).execute({
      actor: admin,
      ids: ["a1", "a1"],
    });
    expect(r).toMatchObject({ ok: true, count: 1 });
  });

  it("有一套要重新打包（或還沒打包、只能組完整考卷、找不到）：整批都不匯出，列出哪幾套和原因", async () => {
    const { e, log } = exporter();
    const ws = workspace({ a1: "fresh", b1: "stale", c1: "none", d1: "exam_only" });
    const r = await new ExportStudioSets(ws, e, now).execute({
      actor: admin,
      ids: ["a1", "b1", "c1", "d1", "x1"],
    });
    expect(r).toEqual({
      ok: false,
      reason: "notReady",
      sets: [
        { id: "b1", block: "stale" },
        { id: "c1", block: "none" },
        { id: "d1", block: "exam_only" },
        { id: "x1", block: "missing" },
      ],
    });
    expect(log).toEqual([]);
  });

  it("狀態是最新、但成品檔案不齊：當作找不到，不匯出", async () => {
    const { e, log } = exporter();
    const r = await new ExportStudioSets(
      workspace({ a1: "fresh" }, ["a1"]),
      e,
      now,
    ).execute({ actor: admin, ids: ["a1"] });
    expect(r).toEqual({
      ok: false,
      reason: "notReady",
      sets: [{ id: "a1", block: "missing" }],
    });
    expect(log).toEqual([]);
  });

  it("出題工具給的格式不認得：當作找不到", async () => {
    const { e } = exporter();
    const ws = { ...workspace({ a1: "fresh" }), view: async () => ({ format: 99 }) };
    const r = await new ExportStudioSets(ws, e, now).execute({
      actor: admin,
      ids: ["a1"],
    });
    expect(r).toMatchObject({
      reason: "notReady",
      sets: [{ id: "a1", block: "missing" }],
    });
  });

  it("不是 macOS、打不開 Finder：照樣匯出，告訴畫面沒打開", async () => {
    const { e } = exporter({ opens: false });
    const r = await new ExportStudioSets(workspace({ a1: "fresh" }), e, now).execute({
      actor: admin,
      ids: ["a1"],
    });
    expect(r).toMatchObject({ ok: true, opened: false });
  });

  it("關卡同工作室：正式環境（沒有出題資料夾）、沒登入、不是管理員都不能匯出", async () => {
    const { e, log } = exporter();
    const ws = workspace({ a1: "fresh" });
    for (const [w, actor] of [
      [null, admin],
      [ws, null],
      [ws, account(["teacher", "student"])],
    ] as const) {
      const r = await new ExportStudioSets(w, e, now).execute({ actor, ids: ["a1"] });
      expect(r).toEqual({ ok: false, reason: "denied" });
    }
    expect(log).toEqual([]);
  });

  it("沒設定目的資料夾：不能匯出，畫面提示要設定", async () => {
    const r = await new ExportStudioSets(workspace({ a1: "fresh" }), null, now).execute({
      actor: admin,
      ids: ["a1"],
    });
    expect(r).toEqual({ ok: false, reason: "notConfigured" });
  });

  it("目的資料夾不存在：明講位置，不自己建", async () => {
    const { e, log } = exporter({ ready: false });
    const r = await new ExportStudioSets(workspace({ a1: "fresh" }), e, now).execute({
      actor: admin,
      ids: ["a1"],
    });
    expect(r).toEqual({
      ok: false,
      reason: "exportFolderMissing",
      location: "/Users/me/Downloads",
    });
    expect(log).toEqual([]);
  });

  it("沒勾、編號不合規（例如帶路徑）、一次太多：擋下", async () => {
    const { e } = exporter();
    const ex = new ExportStudioSets(workspace({ a1: "fresh" }), e, now);
    const many = Array.from({ length: EXPORT_MAX + 1 }, (_, i) => `s${i}`);
    for (const ids of [[], ["../a1"], ["A1"], many]) {
      expect(await ex.execute({ actor: admin, ids })).toEqual({
        ok: false,
        reason: "badRequest",
      });
    }
  });
});
