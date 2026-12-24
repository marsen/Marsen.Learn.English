import { readFileSync } from "node:fs";
import { PGlite } from "@electric-sql/pglite";
import { drizzle } from "drizzle-orm/pglite";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Account } from "@/domain/account/account";
import { GetMonthlyStats } from "@/application/stats/getMonthlyStats";
import { RunStatsCleanup } from "@/application/stats/runStatsCleanup";
import type { Db } from "@/infrastructure/db/client";
import * as schema from "@/infrastructure/db/schema";
import { DrizzleStatsRepository } from "@/infrastructure/persistence/drizzleStatsRepository";
import {
  checkStatsDemo,
  insertStatsDemo,
  statsDemoExpected,
  statsDemoPlan,
} from "./statsDemo";

/** 假資料 → 清理 → 核對，在 PGlite 跑一遍：stats:demo 印出來的預期數字要跟真的跑出來的一樣（#402） */
const DRIZZLE_DIR = new URL("../../../drizzle/", import.meta.url);

let pg: PGlite;
let db: Db;

beforeAll(async () => {
  pg = new PGlite();
  const journal: { entries: { tag: string }[] } = JSON.parse(
    readFileSync(new URL("meta/_journal.json", DRIZZLE_DIR), "utf8"),
  );
  for (const { tag } of journal.entries) {
    const text = readFileSync(new URL(`${tag}.sql`, DRIZZLE_DIR), "utf8");
    for (const stmt of text.split("--> statement-breakpoint"))
      if (stmt.trim()) await pg.exec(stmt);
  }
  db = drizzle(pg, { schema }) as unknown as Db;
}, 60_000);

afterAll(async () => {
  await pg.close();
});

const admin: Account = {
  id: "a",
  email: "a@x.test",
  roles: ["admin"],
  createdAt: new Date(0),
};

const reset = () =>
  pg.exec(
    `TRUNCATE stats_monthly, stats_monthly_sets, exam_attempts, login_tokens, accounts CASCADE`,
  );

async function runOnce(now: Date) {
  const plan = statsDemoPlan();
  const repo = new DrizzleStatsRepository(db);
  await insertStatsDemo(db, now);
  const before = await checkStatsDemo(db);
  expect(before.map((r) => r.left)).toEqual(plan.groups.map((g) => g.rows));
  const cleaned = await new RunStatsCleanup(repo).execute({ now });
  expect(cleaned).toMatchObject({
    loginTokensDeleted: plan.loginTokensToDelete,
    guestAttemptsDeleted: plan.guestAttemptsToDelete,
  });
  expect((await checkStatsDemo(db)).filter((r) => !r.ok)).toEqual([]);
  const view = (await new GetMonthlyStats(repo).execute({ actor: admin }))!;
  expect({
    months: view.months.filter((m) => m.started > 0 || m.loginSent > 0),
    sets: view.sets,
  }).toEqual(statsDemoExpected(now));
}

describe("stats:demo（PGlite）", () => {
  it.each([
    "2026-12-24T07:00:00Z",
    "2026-12-31T16:00:00Z", // 台灣 1/1 00:00
    "2027-03-31T15:59:59Z", // 台灣 3/31 最後一秒
    "2028-02-29T04:00:00Z",
    "2027-08-31T04:00:00Z",
  ])("%s 跑：清理後的筆數和統計頁的數字都跟預期一樣，重跑也一樣", async (iso) => {
    await reset();
    await runOnce(new Date(iso));
    await runOnce(new Date(iso));
  });

  it("不動沒有記號的資料", async () => {
    await reset();
    await pg.exec(`
      INSERT INTO accounts (email) VALUES ('owner@x.test');
      INSERT INTO exam_attempts (set_id, guest_id, started_at) VALUES ('s1', 'real', '2026-12-01');
      INSERT INTO login_tokens (token_hash, email, expires_at) VALUES ('h', 'stats@example.com', now());
      INSERT INTO stats_monthly VALUES ('2026-11', 1, 2, 3, now());
      INSERT INTO stats_monthly_sets VALUES ('2026-11', 's1', 1, 1, 1, 1, 1);
    `);
    const now = new Date("2026-12-24T07:00:00Z");
    await insertStatsDemo(db, now);
    await insertStatsDemo(db, now);
    const { rows } = await pg.query(`SELECT
      (SELECT count(*)::int FROM accounts WHERE email = 'owner@x.test') AS account,
      (SELECT count(*)::int FROM exam_attempts WHERE guest_id = 'real') AS attempt,
      (SELECT count(*)::int FROM login_tokens WHERE token_hash = 'h') AS token,
      (SELECT count(*)::int FROM stats_monthly WHERE month = '2026-11') AS month,
      (SELECT count(*)::int FROM stats_monthly_sets WHERE month = '2026-11') AS set,
      (SELECT count(*)::int FROM accounts) AS accounts,
      (SELECT count(*)::int FROM exam_attempts) AS attempts`);
    expect(rows[0]).toEqual({
      account: 1,
      attempt: 1,
      token: 1,
      month: 1,
      set: 1,
      accounts: 4,
      attempts: 11,
    });
  });
});
