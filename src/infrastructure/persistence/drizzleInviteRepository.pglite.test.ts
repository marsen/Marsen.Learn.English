import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { PGlite } from "@electric-sql/pglite";
import { drizzle } from "drizzle-orm/pglite";
import { afterAll, beforeAll } from "vitest";
import type { Db } from "@/infrastructure/db/client";
import * as schema from "@/infrastructure/db/schema";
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
