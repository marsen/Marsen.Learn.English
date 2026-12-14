import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { PGlite } from "@electric-sql/pglite";
import { drizzle } from "drizzle-orm/pglite";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Db } from "@/infrastructure/db/client";
import * as schema from "@/infrastructure/db/schema";
import { DrizzleHoldingRepository } from "./drizzleHoldingRepository";
import { holdingRepositoryCases } from "./holdingRepository.cases";

/**
 * 在記憶體裡的 PostgreSQL（PGlite）跑真的 migration 和真的 SQL（#370）：
 * 發放的那一句條件式 SQL、冪等索引、migration 0019 的補發。不連任何外部資料庫。
 */

const DRIZZLE_DIR = new URL("../../../drizzle/", import.meta.url);
const journal: { entries: { tag: string }[] } = JSON.parse(
  readFileSync(new URL("meta/_journal.json", DRIZZLE_DIR), "utf8"),
);

/** 跑 migration 檔（照 journal 順序）；until：跑到這個 tag 之前就停 */
async function migrate(pg: PGlite, until?: string) {
  for (const { tag } of journal.entries) {
    if (tag === until) return;
    const text = readFileSync(new URL(`${tag}.sql`, DRIZZLE_DIR), "utf8");
    for (const stmt of text.split("--> statement-breakpoint"))
      if (stmt.trim()) await pg.exec(stmt);
  }
}

const migration0019 = () =>
  readFileSync(new URL("0019_holding_grants.sql", DRIZZLE_DIR), "utf8")
    .split("--> statement-breakpoint")
    .filter((s) => s.trim());

let pg: PGlite;
let uploader: string;

async function addAccount(roles: string[] = []): Promise<string> {
  const id = randomUUID();
  await pg.query(`INSERT INTO accounts (id, email) VALUES ($1, $2)`, [
    id,
    `${id}@x.test`,
  ]);
  for (const role of roles)
    await pg.query(`INSERT INTO account_roles (account_id, role) VALUES ($1, $2)`, [
      id,
      role,
    ]);
  return id;
}

async function addSet(
  setId: string,
  over: { status?: string; access?: string; deleted?: boolean } = {},
) {
  await pg.query(
    `INSERT INTO exam_sets (set_id, title, topic, question_count, paper, timing, audio_key,
       ai_verdict, status, access, uploaded_by, uploaded_at, deleted_at)
     VALUES ($1, $1, 't', 10, '{}', '{"totalSeconds":60,"events":[]}', 'k', 'pass', $2, $3, $4, now(), $5)`,
    [
      setId,
      over.status ?? "approved",
      over.access ?? "members",
      uploader,
      over.deleted ? new Date() : null,
    ],
  );
}

async function reset() {
  await pg.exec(`TRUNCATE exam_set_holdings, exam_attempts, exam_sets, accounts CASCADE`);
  uploader = await addAccount(["admin"]);
}

beforeAll(async () => {
  pg = new PGlite();
  await migrate(pg);
}, 60_000);

afterAll(async () => {
  await pg.close();
});

holdingRepositoryCases("資料庫版（PGlite）", async () => {
  await reset();
  return {
    repo: new DrizzleHoldingRepository(drizzle(pg, { schema }) as unknown as Db),
    addSet,
    addAccount: () => addAccount(["student"]),
    async release(accountId, setId) {
      await pg.query(
        `UPDATE exam_set_holdings SET released_at = now()
         WHERE account_id = $1 AND set_id = $2 AND scope = 'full' AND released_at IS NULL`,
        [accountId, setId],
      );
    },
  };
});

describe("migration 0019：既有會員保留現在考得到的全部", () => {
  /** 用另一個乾淨的資料庫，只跑到 0018，放好資料再跑 0019 */
  let old: PGlite;
  const ids: Record<string, string> = {};

  beforeAll(async () => {
    old = new PGlite();
    await migrate(old, "0019_holding_grants");
    const acc = async (name: string, roles: string[]) => {
      const id = randomUUID();
      ids[name] = id;
      await old.query(`INSERT INTO accounts (id, email) VALUES ($1, $2)`, [
        id,
        `${name}@x.test`,
      ]);
      for (const role of roles)
        await old.query(`INSERT INTO account_roles (account_id, role) VALUES ($1, $2)`, [
          id,
          role,
        ]);
    };
    await acc("admin", ["admin"]);
    await acc("student", ["student"]);
    await acc("teacher", ["teacher"]);
    await acc("noRole", []);
    const set = async (setId: string, status: string, access: string, deleted = false) =>
      old.query(
        `INSERT INTO exam_sets (set_id, title, topic, question_count, paper, timing, audio_key,
           ai_verdict, status, access, uploaded_by, uploaded_at, deleted_at)
         VALUES ($1, $1, 't', 10, '{}', '{"totalSeconds":60,"events":[]}', 'k', 'pass', $2, $3, $4, now(), $5)`,
        [setId, status, access, ids.admin, deleted ? new Date() : null],
      );
    await set("members-ok", "approved", "members");
    await set("public", "pending_review", "public");
    await set("members-pending", "pending_review", "members");
    await set("members-rejected", "rejected", "members");
    await set("unlisted", "approved", "unlisted");
    await set("deleted", "approved", "members", true);
    // 學生考過下架的那張（#368 回填要再跑一次）：取最早一次開始考的時間
    for (const startedAt of ["2026-12-01T00:00:00Z", "2026-11-01T00:00:00Z"])
      await old.query(
        `INSERT INTO exam_attempts (id, set_id, account_id, started_at, answers)
         VALUES ($1, 'unlisted', $2, $3, '{}')`,
        [randomUUID(), ids.student, startedAt],
      );
    for (const stmt of migration0019()) await old.exec(stmt);
  }, 60_000);

  afterAll(async () => {
    await old.close();
  });

  const holdings = async (name: string) =>
    (
      await old.query<{ set_id: string }>(
        `SELECT set_id FROM exam_set_holdings
         WHERE account_id = $1 AND released_at IS NULL AND scope = 'full' ORDER BY set_id`,
        [ids[name]],
      )
    ).rows.map((r) => r.set_id);

  it("應該補給學生、老師合格的上架考卷＋公開考卷，再加上考過的", async () => {
    expect(await holdings("student")).toEqual(["members-ok", "public", "unlisted"]);
    expect(await holdings("teacher")).toEqual(["members-ok", "public"]);
  });

  it("應該不補給只有管理員角色、沒有角色的帳號", async () => {
    expect(await holdings("admin")).toEqual([]);
    expect(await holdings("noRole")).toEqual([]);
  });

  it("應該讓考過的那筆取得時間是最早一次開始考", async () => {
    const r = await old.query<{ acquired_at: Date; source: string }>(
      `SELECT acquired_at, source FROM exam_set_holdings WHERE account_id = $1 AND set_id = 'unlisted'`,
      [ids.student],
    );
    expect(r.rows).toHaveLength(1);
    expect(r.rows[0].source).toBe("legacy");
    expect(new Date(r.rows[0].acquired_at).toISOString()).toBe(
      "2026-11-01T00:00:00.000Z",
    );
  });

  it("應該可以重跑，筆數不變", async () => {
    const count = async () =>
      Number(
        (
          await old.query<{ n: number }>(
            `SELECT count(*)::int AS n FROM exam_set_holdings`,
          )
        ).rows[0].n,
      );
    const before = await count();
    for (const stmt of migration0019().slice(1)) await old.exec(stmt);
    expect(await count()).toBe(before);
  });
});
