import { ROLES, type Role } from "@/domain/account/role";
import {
  GUEST_PERMISSIONS,
  PERMISSIONS,
  ROLE_PERMISSIONS,
  type Permission,
} from "@/domain/account/permission";

/**
 * Feature map（#367）：從頁面的守門程式產生「路由 → 需要的功能 → 能用的角色」對照表（docs/feature-map.md）。
 * 這裡只放純函式（輸入原始碼字串），讀檔、比對在 featureMap.test.ts；重產：pnpm feature-map。
 *
 * 只看頁面進得去的那道門（page.tsx 的守門函式）。進去之後內容再依功能判斷的（例如考卷開放對象、
 * 看正解、總覽依角色分區）在各 use case 裡，不列在表上。
 */

export const PAGES_DIR = "src/app/[locale]";
export const FEATURE_MAP_PATH = "docs/feature-map.md";
export const STUDIO_GATE_PATH = "src/application/studio/studioGate.ts";
export const REGENERATE_COMMAND = "pnpm feature-map";
export const TODO_ACTION = "（待補）";
export const GUEST = "路人";

export type Guard =
  | { kind: "public" }
  | { kind: "login" }
  | { kind: "permission"; anyOf: Permission[] }
  | { kind: "studio"; anyOf: Permission[] };

export type PageRow = { route: string; guard: Guard };

/** 拿掉註解（註解裡提到函式名稱不算） */
const code = (src: string) =>
  src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");

function permissionsIn(text: string, where: string): Permission[] {
  const found = [...text.matchAll(/"([^"]+)"/g)].map((m) => m[1]);
  const unknown = found.filter((p) => !(PERMISSIONS as readonly string[]).includes(p));
  if (found.length === 0 || unknown.length > 0)
    throw new Error(`${where}：看不懂的功能 ${JSON.stringify(found)}`);
  return found as Permission[];
}

/** 工作室關卡要的功能：studioGate.ts 裡 can(actor.roles, "…") 那一個 */
export function parseStudioPermission(studioGateSource: string): Permission[] {
  const m = code(studioGateSource).match(/\bcan\(\s*actor\.roles\s*,\s*("[^"]+")\s*\)/);
  if (!m) throw new Error(`${STUDIO_GATE_PATH}：找不到 can(actor.roles, "…")`);
  return permissionsIn(m[1], STUDIO_GATE_PATH);
}

/**
 * page.tsx 的守門：
 * - requirePermission("x" | ["x", "y"], …)：要登入，且有其中一個功能
 * - leaveIfDenied(…)：工作室關卡（功能看 studioGate.ts）
 * - requireAccount(…)：登入就能進
 * - 都沒有：公開（路人也能進）
 */
export function parseGuard(pageSource: string, studioPermission: Permission[]): Guard {
  const src = code(pageSource);
  const required = src.match(/\brequirePermission\(\s*(\[[^\]]*\]|"[^"]*")/);
  if (required)
    return { kind: "permission", anyOf: permissionsIn(required[1], "requirePermission") };
  if (/\bleaveIfDenied\s*\(/.test(src))
    return { kind: "studio", anyOf: studioPermission };
  if (/\brequireAccount\s*\(/.test(src)) return { kind: "login" };
  return { kind: "public" };
}

/** src/app/[locale]/admin/sets/[setId]/page.tsx → /admin/sets/[setId] */
export function routeOf(pagePath: string): string {
  const prefix = `${PAGES_DIR}/`;
  if (!pagePath.startsWith(prefix) || !pagePath.endsWith("/page.tsx"))
    throw new Error(`不是 ${PAGES_DIR} 底下的 page.tsx：${pagePath}`);
  const inner = pagePath.slice(prefix.length, -"page.tsx".length).replace(/\/$/, "");
  return `/${inner}`;
}

/** 能進這頁的角色（路人排最後） */
export function whoCanUse(guard: Guard): string[] {
  if (guard.kind === "public") return [...ROLES, GUEST];
  if (guard.kind === "login") return [...ROLES];
  return ROLES.filter((r: Role) =>
    guard.anyOf.some((p) => ROLE_PERMISSIONS[r].includes(p)),
  );
}

const GUARD_LABEL: Record<Guard["kind"], string> = {
  public: "公開",
  login: "要登入",
  permission: "要登入＋功能",
  studio: "工作室關卡（只有本機）",
};

const NONE = "—";

/** 從現有的 feature-map.md 取回手寫的「主要操作」（路由 → 文字） */
export function parseActions(existing: string): Map<string, string> {
  const actions = new Map<string, string>();
  for (const line of existing.split("\n")) {
    const m = line.match(/^\|\s*`(\/[^`]*)`\s*\|.*\|\s*([^|]*?)\s*\|\s*$/);
    if (m) actions.set(m[1], m[2]);
  }
  return actions;
}

function roleTable(): string[] {
  const columns = [...ROLES, GUEST];
  const has = (who: string, p: Permission) =>
    who === GUEST
      ? GUEST_PERMISSIONS.includes(p)
      : ROLE_PERMISSIONS[who as Role].includes(p);
  return [
    `| 功能 | ${columns.join(" | ")} |`,
    `| --- | ${columns.map(() => ":---:").join(" | ")} |`,
    ...PERMISSIONS.map(
      (p) => `| \`${p}\` | ${columns.map((w) => (has(w, p) ? "✓" : "")).join(" | ")} |`,
    ),
  ];
}

/** 產生 docs/feature-map.md 的內容；existing 是現有檔案（保留「主要操作」） */
export function renderFeatureMap(pages: PageRow[], existing: string): string {
  const actions = parseActions(existing);
  const rows = [...pages]
    .sort((a, b) => (a.route < b.route ? -1 : a.route > b.route ? 1 : 0))
    .map(({ route, guard }) => {
      const needs =
        "anyOf" in guard ? guard.anyOf.map((p) => `\`${p}\``).join("、") : NONE;
      const action = actions.get(route)?.trim() || TODO_ACTION;
      return `| \`${route}\` | ${GUARD_LABEL[guard.kind]} | ${needs} | ${whoCanUse(guard).join("、")} | ${action} |`;
    });
  return [
    "# Feature map：路由 → 功能 → 角色",
    "",
    `<!-- 這份檔案由 src/app/lib/featureMap.test.ts 產生，跟程式不一致時測試會失敗。重產：${REGENERATE_COMMAND} -->`,
    "",
    `由程式產生：頁面的守門（\`src/app/[locale]/**/page.tsx\`）對照 \`src/domain/account/permission.ts\` 的 \`ROLE_PERMISSIONS\`、\`GUEST_PERMISSIONS\`。`,
    `改了頁面、守門或權限後跑 \`${REGENERATE_COMMAND}\` 重產。只有「主要操作」一欄手寫，重產時會保留；新頁面會是「${TODO_ACTION}」，補上一行才會過測試。`,
    "",
    "- 網址前面都有語言（`/zh-TW`、`/en`），表裡省略",
    "- 「需要的功能」有好幾個時，有其中一個就能進",
    "- 表上只有進得去的那道門；進去之後內容再依功能判斷的（考卷開放對象與擁有、看正解、總覽依角色分區…）在各 use case 裡",
    "- 「要登入」的頁面，沒有角色的帳號也進得去（等同路人的功能）",
    "",
    "## 路由",
    "",
    "| 路由 | 守門 | 需要的功能 | 能用的角色 | 主要操作 |",
    "| --- | --- | --- | --- | --- |",
    ...rows,
    "",
    "## 角色 → 功能",
    "",
    ...roleTable(),
    "",
  ].join("\n");
}
