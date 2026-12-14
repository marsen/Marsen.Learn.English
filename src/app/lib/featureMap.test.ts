import { describe, it, expect } from "vitest";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import {
  FEATURE_MAP_PATH,
  GUEST,
  PAGES_DIR,
  REGENERATE_COMMAND,
  STUDIO_GATE_PATH,
  TODO_ACTION,
  parseActions,
  parseGuard,
  parseStudioPermission,
  renderFeatureMap,
  routeOf,
  whoCanUse,
} from "./featureMap";

function filesUnder(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? filesUnder(path) : [path];
  });
}

describe("parseGuard", () => {
  const studio = ["useStudio" as const];

  it("應該把 requirePermission 的單一功能當成守門", () => {
    expect(
      parseGuard(`await requirePermission("manageRoles", "/admin/accounts");`, studio),
    ).toEqual({ kind: "permission", anyOf: ["manageRoles"] });
  });

  it("應該把 requirePermission 的一組功能都列出來（有其中一個就能進）", () => {
    const src = `await requirePermission(["uploadSets", "reviewSets"], "/admin/sets");`;
    expect(parseGuard(src, studio)).toEqual({
      kind: "permission",
      anyOf: ["uploadSets", "reviewSets"],
    });
  });

  it("應該把 leaveIfDenied 當成工作室關卡", () => {
    expect(parseGuard(`await leaveIfDenied(result, back);`, studio)).toEqual({
      kind: "studio",
      anyOf: ["useStudio"],
    });
  });

  it("應該把只有 requireAccount 的頁面當成登入就能進", () => {
    expect(parseGuard(`const a = await requireAccount();`, studio)).toEqual({
      kind: "login",
    });
  });

  it("應該把沒有守門的頁面當成公開，註解裡提到的不算", () => {
    const src = `// requirePermission("manageRoles")\n/* requireAccount() */\nconst a = await getCurrentAccount();`;
    expect(parseGuard(src, studio)).toEqual({ kind: "public" });
  });

  it("應該在功能名稱打錯時丟錯，不默默產生錯的表", () => {
    expect(() =>
      parseGuard(`await requirePermission("manageRole", "/x");`, studio),
    ).toThrow();
  });
});

describe("parseStudioPermission", () => {
  it("應該從工作室關卡取出要的功能", () => {
    expect(
      parseStudioPermission(`if (!can(actor.roles, "useStudio")) return x;`),
    ).toEqual(["useStudio"]);
  });

  it("應該在找不到時丟錯", () => {
    expect(() => parseStudioPermission("return ok;")).toThrow();
  });
});

describe("routeOf", () => {
  it("應該把 page.tsx 的路徑換成不帶語言的路由", () => {
    expect(routeOf("src/app/[locale]/admin/sets/[setId]/page.tsx")).toBe(
      "/admin/sets/[setId]",
    );
    expect(routeOf("src/app/[locale]/page.tsx")).toBe("/");
  });
});

describe("whoCanUse", () => {
  it("應該讓公開頁路人和每個角色都能用", () => {
    expect(whoCanUse({ kind: "public" })).toEqual(["admin", "teacher", "student", GUEST]);
  });

  it("應該讓要登入的頁面每個角色都能用、路人不行", () => {
    expect(whoCanUse({ kind: "login" })).toEqual(["admin", "teacher", "student"]);
  });

  it("應該只列出有其中一個功能的角色", () => {
    expect(whoCanUse({ kind: "permission", anyOf: ["manageRoles"] })).toEqual(["admin"]);
    expect(
      whoCanUse({ kind: "permission", anyOf: ["uploadSets", "reviewSets"] }),
    ).toEqual(["admin", "teacher"]);
  });
});

describe("renderFeatureMap", () => {
  const pages = [{ route: "/exam", guard: { kind: "public" as const } }];

  it("應該保留手寫的「主要操作」", () => {
    const first = renderFeatureMap(pages, "");
    const edited = first.replace(`| ${TODO_ACTION} |`, "| 選一張考卷開始考 |");
    expect(renderFeatureMap(pages, edited)).toBe(edited);
  });

  it("應該讓新路由的「主要操作」是待補", () => {
    expect(parseActions(renderFeatureMap(pages, "")).get("/exam")).toBe(TODO_ACTION);
  });
});

describe(`${FEATURE_MAP_PATH} 跟程式一致`, () => {
  const studio = parseStudioPermission(readFileSync(STUDIO_GATE_PATH, "utf8"));
  const pages = filesUnder(PAGES_DIR)
    .filter((f) => f.endsWith("/page.tsx"))
    .map((f) => ({
      route: routeOf(f),
      guard: parseGuard(readFileSync(f, "utf8"), studio),
    }));
  const existing = existsSync(FEATURE_MAP_PATH)
    ? readFileSync(FEATURE_MAP_PATH, "utf8")
    : "";

  it("應該找得到頁面（掃描本身沒壞）", () => {
    expect(pages.length).toBeGreaterThanOrEqual(13);
  });

  it(`應該跟產生的內容一樣（不一樣就跑 ${REGENERATE_COMMAND}）`, async () => {
    await expect(renderFeatureMap(pages, existing)).toMatchFileSnapshot(
      `../../../${FEATURE_MAP_PATH}`,
      `${FEATURE_MAP_PATH} 跟程式不一致，跑 ${REGENERATE_COMMAND} 重產`,
    );
  });

  it("應該每條路由都寫了「主要操作」", () => {
    const missing = [...parseActions(existing)].filter(([, a]) => a === TODO_ACTION);
    expect(
      missing.map(([route]) => route),
      `在 ${FEATURE_MAP_PATH} 補上這些路由的「主要操作」（一行）`,
    ).toEqual([]);
  });
});
