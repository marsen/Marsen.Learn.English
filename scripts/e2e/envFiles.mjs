// 路人主線實跑（#378）：找出要讀的設定檔。
// 腳本常在另一個 worktree 跑（平常目錄的 3100 有 next dev），那裡沒有 .env.local；
// 所以每個檔案先找執行的目錄，沒有再找主 checkout（git common dir 所在的目錄），不用複製。
// 這裡只找路徑、解析成物件，不印任何設定值。
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { basename, dirname, join } from "node:path";
import { parseEnv } from "node:util";

/** 一般設定（網站平常用的那份） */
export const LOCAL_FILE = ".env.local";
/** e2e 專用設定：只需要 E2E_RESET_DB_HOST；不進 git（.gitignore 的 .env*.local） */
export const E2E_FILE = ".env.e2e.local";

/**
 * 主 checkout 的目錄（git worktree 共用的 .git 所在處）。不是 git 目錄、或 .git 不是一般資料夾時回 null。
 * @param {string} root
 * @returns {string | null}
 */
export function mainCheckoutDir(root) {
  // 只看 root 自己：git hook（例如 husky）會帶 GIT_DIR 等變數，留著的話會指到別的 repo
  const env = { ...process.env };
  for (const k of Object.keys(env)) if (k.startsWith("GIT_")) delete env[k];
  const r = spawnSync(
    "git",
    ["rev-parse", "--path-format=absolute", "--git-common-dir"],
    { cwd: root, encoding: "utf8", env },
  );
  if (r.status !== 0) return null;
  const commonDir = r.stdout.trim();
  return basename(commonDir) === ".git" ? dirname(commonDir) : null;
}

/**
 * 依序在 dirs 找 name，回第一個存在的完整路徑（純函式，存在與否由 exists 判斷）。
 * @param {string} name
 * @param {(string | null)[]} dirs
 * @param {(path: string) => boolean} exists
 * @returns {string | null}
 */
export function findFirst(name, dirs, exists) {
  for (const dir of dirs) {
    if (!dir) continue;
    const p = join(dir, name);
    if (exists(p)) return p;
  }
  return null;
}

/**
 * 讀 .env.local 與 .env.e2e.local（各自先找 root，沒有再找主 checkout）。
 * @param {string} root
 * @param {string | null} [main] 主 checkout 的目錄；預設由 git 找（測試傳進來，免得碰到真的設定檔）
 * @returns {{ local: Record<string, string>; e2e: Record<string, string>; localPath: string | null; e2ePath: string | null }}
 */
export function readEnvFiles(root, main = mainCheckoutDir(root)) {
  const dirs = main && main !== root ? [root, main] : [root];
  const localPath = findFirst(LOCAL_FILE, dirs, existsSync);
  const e2ePath = findFirst(E2E_FILE, dirs, existsSync);
  const read = (p) => (p ? parseEnv(readFileSync(p, "utf8")) : {});
  return { local: read(localPath), e2e: read(e2ePath), localPath, e2ePath };
}

/** next dev 在開發模式會自己讀的檔（@next/env），在執行的目錄找 */
export const NEXT_DEV_ENV_FILES = [
  ".env.development.local",
  ".env.local",
  ".env.development",
  ".env",
];

/**
 * 執行的目錄自己的 .env* 裡，有寫到 keys 的檔（只回檔名和 key 名稱，不回值）。
 * next dev 會把腳本拿掉的 key 從這些檔補回去（第一次編譯完、或檔案改動時 @next/env 會重讀），所以有就要中止。
 * @param {string} root
 * @param {string[]} keys
 * @returns {{ file: string; keys: string[] }[]}
 */
export function nextDevEnvLeaks(root, keys) {
  const leaks = [];
  for (const file of NEXT_DEV_ENV_FILES) {
    const p = join(root, file);
    if (!existsSync(p)) continue;
    const parsed = parseEnv(readFileSync(p, "utf8"));
    const found = keys.filter((k) => k in parsed);
    if (found.length > 0) leaks.push({ file, keys: found });
  }
  return leaks;
}
