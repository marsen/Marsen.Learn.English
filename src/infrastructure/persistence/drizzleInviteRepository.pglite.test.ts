import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { PGlite } from "@electric-sql/pglite";
import { drizzle } from "drizzle-orm/pglite";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Account } from "@/domain/account/account";
import { GrantHoldings } from "@/application/collection/grantHoldings";
import type { Db } from "@/infrastructure/db/client";
import * as schema from "@/infrastructure/db/schema";
import { DrizzleHoldingRepository } from "./drizzleHoldingRepository";
import { DrizzleInviteRepository } from "./drizzleInviteRepository";
import { inviteRepositoryCases } from "./inviteRepository.cases";

/** 在記憶體裡的 PostgreSQL（PGlite）跑真的 migration 和真的 SQL（#354），不連任何外部資料庫。 */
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

const reset = () => pg.exec(`TRUNCATE exam_set_holdings, exam_sets, accounts CASCADE`);

async function addAccount(): Promise<string> {
  const id = randomUUID();
  await pg.query(`INSERT INTO accounts (id, email) VALUES ($1, $2)`, [
    id,
    `${id}@x.test`,
  ]);
  return id;
}

inviteRepositoryCases("資料庫版（PGlite）", async () => {
  await reset();
  return {
    repo: new DrizzleInviteRepository(db),
    addAccount,
    async revoke(code) {
      await pg.query(`UPDATE invite_codes SET revoked_at = now() WHERE code = $1`, [
        code,
      ]);
    },
  };
});

describe("資料庫版（PGlite）：發放邀請的考卷", () => {
  it("應該在重複看、同時看時雙方都只多 1 份", async () => {
    await reset();
    const [uploader, inviter, friend] = [
      await addAccount(),
      await addAccount(),
      await addAccount(),
    ];
    for (let i = 1; i <= 8; i++)
      await pg.query(
        `INSERT INTO exam_sets (set_id, title, topic, question_count, paper, timing, audio_key,
           ai_verdict, status, access, uploaded_by, uploaded_at)
         VALUES ($1, $1, 't', 10, '{}', '{"totalSeconds":60,"events":[]}', 'k', 'pass', 'approved', 'members', $2, now())`,
        [`s${i}`, uploader],
      );
    const now = new Date("2026-12-22T01:00:00Z");
    const invites = new DrizzleInviteRepository(db);
    await invites.recordInvitation({
      inviteeId: friend,
      inviterId: inviter,
      code: "aaaaaaaaaaaa",
      at: now,
    });
    const grants = new GrantHoldings(
      new DrizzleHoldingRepository(db),
      { signupCount: 3, inviteMax: 5 },
      invites,
    );
    const student = (id: string): Account => ({
      id,
      email: `${id}@x.test`,
      roles: ["student"],
      createdAt: now,
    });
    for (const id of [inviter, friend]) {
      await Promise.all([
        grants.visit(student(id), now),
        grants.visit(student(id), now),
        grants.visit(student(id), now),
      ]);
      await grants.visit(student(id), now);
    }
    const sources = async (id: string) =>
      (
        await pg.query<{ source: string; n: number }>(
          `SELECT source, count(*)::int AS n FROM exam_set_holdings
           WHERE account_id = $1 GROUP BY source ORDER BY source`,
          [id],
        )
      ).rows;
    expect(await sources(inviter)).toEqual([
      { source: "invite", n: 1 },
      { source: "signup", n: 3 },
    ]);
    expect(await sources(friend)).toEqual([
      { source: "invited", n: 1 },
      { source: "signup", n: 3 },
    ]);
  });
});
