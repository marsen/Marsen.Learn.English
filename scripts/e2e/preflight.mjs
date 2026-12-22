// 路人主線實跑（#378）：清資料庫之前，先確認網站起得來，起不來就不要先把資料庫砍掉。
// - port 被佔用：Playwright 不會拿別人的網站來測（reuseExistingServer: false），會直接失敗
// - 同一個目錄已經有 next dev：Next 16 的 next dev 會鎖住 .next/dev/lock（node_modules/next/dist/build/lockfile.js），
//   同一目錄只能跑一個，第二個直接結束
import { createRequire } from "node:module";
import { existsSync, readFileSync } from "node:fs";
import { connect, createServer } from "node:net";
import { join } from "node:path";

/**
 * 判斷結果 → 中止訊息（純函式）。沒有問題回空陣列。
 * @param {{
 *   port: number;
 *   root: string;
 *   busyOn: string[];
 *   lock: { held: false } | { held: true; pid?: number; appUrl?: string };
 * }} input
 * @returns {string[]}
 */
export function preflightProblems({ port, root, busyOn, lock }) {
  const problems = [];
  if (busyOn.length > 0)
    problems.push(
      `port ${port} 已經有程序在用（${busyOn.join("、")}），這個腳本要自己在 ${port} 起網站。` +
        `找出是誰：lsof -nP -iTCP:${port} -sTCP:LISTEN，關掉它再跑`,
    );
  if (lock.held) {
    const who = [
      lock.pid !== undefined ? `pid ${lock.pid}` : null,
      lock.appUrl ? `網址 ${lock.appUrl}` : null,
    ]
      .filter(Boolean)
      .join("、");
    problems.push(
      `這個目錄（${root}）已經有別的 next dev 在跑${who ? `（${who}）` : ""}。` +
        "Next 16 同一個目錄只能跑一個 next dev，3378 會起不來。" +
        `請關掉它${lock.pid !== undefined ? `（kill ${lock.pid}）` : ""}，` +
        "或改在另一個 worktree 跑 pnpm e2e:guest（不要在平常開發用的目錄跑）",
    );
  }
  return problems;
}

/** 試著連 127.0.0.1、::1，再試著自己在 ::（next dev 預設綁的位置）開一次：只綁其中一個的佔用也抓得到 */
export async function busyAddresses(port) {
  const canConnect = (host) =>
    new Promise((resolve) => {
      const s = connect({ host, port });
      s.setTimeout(1000);
      s.once("connect", () => {
        s.destroy();
        resolve(true);
      });
      s.once("timeout", () => {
        s.destroy();
        resolve(false);
      });
      s.once("error", () => resolve(false));
    });
  const canListen = (host) =>
    new Promise((resolve) => {
      const srv = createServer();
      srv.once("error", (e) => resolve(e.code !== "EADDRINUSE"));
      srv.listen({ host, port, exclusive: true }, () => srv.close(() => resolve(true)));
    });
  const busy = [];
  for (const host of ["127.0.0.1", "::1"]) if (await canConnect(host)) busy.push(host);
  if (busy.length === 0 && !(await canListen("::"))) busy.push("::");
  return busy;
}

/**
 * .next/dev/lock 有沒有被別的 next dev 拿著：用 Next 自己的 Lockfile 試著拿一次，拿到就馬上放掉。
 * 鎖檔內容是 next dev 寫的 JSON（pid、網址），拿來寫中止訊息。
 */
export async function devLockStatus(root) {
  const lockPath = join(root, ".next/dev/lock");
  if (!existsSync(join(root, ".next/dev"))) return { held: false };
  const require = createRequire(join(root, "package.json"));
  const { loadBindings } = require("next/dist/build/swc");
  const { Lockfile } = require("next/dist/build/lockfile");
  await loadBindings();
  const mine = Lockfile.tryAcquire(lockPath, { unlockOnExit: false });
  if (mine) {
    mine.unlockSync();
    return { held: false };
  }
  try {
    const info = JSON.parse(readFileSync(lockPath, "utf8"));
    return { held: true, pid: info.pid, appUrl: info.appUrl };
  } catch {
    return { held: true };
  }
}
