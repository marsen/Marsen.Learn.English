import { describe, expect, it } from "vitest";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import type { QgWorkspace } from "./ports";
import { BUNDLE_PATHS_MAX, GetBundlePaths } from "./bundlePaths";

const account = (roles: Role[]): Account => ({
  id: "00000000-0000-0000-0000-000000000001",
  email: "a@marsen.me",
  roles,
  createdAt: new Date(0),
});
const admin = account(["admin"]);

type State = "none" | "fresh" | "stale" | "exam_only";

/** 出題資料夾：每套的打包狀態；有成品的才有資料夾 */
function workspace(sets: Record<string, State>, noDir: string[] = []): QgWorkspace {
  return {
    location: "/qg/results",
    isReady: async () => true,
    view: async (id) =>
      id in sets ? { format: 1, kind: "set", id, bundle: { state: sets[id] } } : null,
    run: async () => ({ ok: true, output: "" }),
    setAudio: async () => null,
    takeAudio: async () => null,
    bundleDir: async (id) =>
      id in sets && !noDir.includes(id) ? `/qg/results/out/${id}` : null,
  };
}

describe("複製打包成品的路徑（#328）", () => {
  it("勾選的都是最新的成品：照勾選順序給各套成品資料夾的路徑，重複的只給一次", async () => {
    const ws = workspace({ "s1-bike-0001": "fresh", "10987537": "fresh" });
    const r = await new GetBundlePaths(ws).execute({
      actor: admin,
      ids: ["s1-bike-0001", "10987537", "s1-bike-0001"],
    });
    expect(r).toEqual({
      ok: true,
      paths: ["/qg/results/out/s1-bike-0001", "/qg/results/out/10987537"],
    });
  });

  it("有一套要重新打包（或還沒打包、只能組完整考卷、找不到）：整批都不給，列出哪幾套和原因", async () => {
    const ws = workspace({ a1: "fresh", b1: "stale", c1: "none", d1: "exam_only" });
    const r = await new GetBundlePaths(ws).execute({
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
  });

  it("狀態是最新、但成品檔案不齊：當作找不到", async () => {
    const r = await new GetBundlePaths(workspace({ a1: "fresh" }, ["a1"])).execute({
      actor: admin,
      ids: ["a1"],
    });
    expect(r).toEqual({
      ok: false,
      reason: "notReady",
      sets: [{ id: "a1", block: "missing" }],
    });
  });

  it("出題工具給的格式不認得：當作找不到", async () => {
    const ws = { ...workspace({ a1: "fresh" }), view: async () => ({ format: 99 }) };
    const r = await new GetBundlePaths(ws).execute({ actor: admin, ids: ["a1"] });
    expect(r).toMatchObject({
      reason: "notReady",
      sets: [{ id: "a1", block: "missing" }],
    });
  });

  it("關卡同工作室：正式環境（沒有出題資料夾）、沒登入、不是管理員都不給", async () => {
    const ws = workspace({ a1: "fresh" });
    for (const [w, actor] of [
      [null, admin],
      [ws, null],
      [ws, account(["teacher", "student"])],
    ] as const) {
      const r = await new GetBundlePaths(w).execute({ actor, ids: ["a1"] });
      expect(r).toEqual({ ok: false, reason: "denied" });
    }
  });

  it("沒勾、編號不合規（例如帶路徑）、一次太多：擋下", async () => {
    const g = new GetBundlePaths(workspace({ a1: "fresh" }));
    const many = Array.from({ length: BUNDLE_PATHS_MAX + 1 }, (_, i) => `s${i}`);
    for (const ids of [[], ["../a1"], ["A1"], many]) {
      expect(await g.execute({ actor: admin, ids })).toEqual({
        ok: false,
        reason: "badRequest",
      });
    }
  });
});
