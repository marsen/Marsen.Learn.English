import { describe, it, expect } from "vitest";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

/**
 * 後台沒有整批的登入檢查（#335 拿掉了 src/proxy.ts），每一頁要自己守門：
 * - page.tsx：呼叫 requireAccount／requirePermission，或工作室的 leaveIfDenied
 * - route.ts：把目前登入的帳號（getCurrentAccount）交給 use case，由 use case 判斷權限
 * 新增後台頁忘了守門，這個測試會擋下來。
 */
const ADMIN = "src/app/admin";
const PAGE_GUARDS = /\b(requireAccount|requirePermission|leaveIfDenied)\s*\(/;

function filesUnder(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? filesUnder(path) : [path];
  });
}

/** 拿掉註解（註解裡提到函式名稱不算） */
const code = (path: string) =>
  readFileSync(path, "utf8")
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/^\s*\/\/.*$/gm, "");

const files = filesUnder(ADMIN);
const pages = files.filter((f) => f.endsWith("/page.tsx"));
const routes = files.filter((f) => f.endsWith("/route.ts"));

describe("後台每一頁都有權限檢查", () => {
  it("應該找得到後台頁（掃描本身沒壞）", () => {
    expect(pages.length).toBeGreaterThanOrEqual(7);
    expect(routes.length).toBeGreaterThanOrEqual(3);
  });

  it("應該每個 page.tsx 都呼叫守門函式", () => {
    expect(pages.filter((p) => !PAGE_GUARDS.test(code(p)))).toEqual([]);
  });

  it("應該每個 route.ts 都把登入的帳號交給 use case 判斷", () => {
    expect(routes.filter((r) => !/\bgetCurrentAccount\s*\(/.test(code(r)))).toEqual([]);
  });
});
