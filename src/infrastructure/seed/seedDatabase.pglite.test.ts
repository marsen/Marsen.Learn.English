import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { PGlite } from "@electric-sql/pglite";
import { drizzle } from "drizzle-orm/pglite";
import { afterAll, describe, expect, it } from "vitest";
import type { Db } from "@/infrastructure/db/client";
import * as schema from "@/infrastructure/db/schema";
import { NodeSha256 } from "@/infrastructure/crypto/nodeSha256";
import { DrizzleAccountRepository } from "@/infrastructure/persistence/drizzleAccountRepository";
import { DrizzleAttemptRepository } from "@/infrastructure/persistence/drizzleAttemptRepository";
import { DrizzleExamSetRepository } from "@/infrastructure/persistence/drizzleExamSetRepository";
import { DrizzleHoldingRepository } from "@/infrastructure/persistence/drizzleHoldingRepository";
import { LocalAudioStorage } from "@/infrastructure/storage/localAudioStorage";
import { fakeTests, makeFakeResults } from "./fakeExamResults";
import { runSeed } from "./runSeed";
import { SEED_PUBLIC_SET_ID, seedDatabase } from "./seedDatabase";
import { SEED_STUDENT_EMAIL, SEED_TEACHER_EMAIL } from "./seedPlan";
import { loadCandidates, readExamFiles } from "./seedSource";

/**
 * 整套種子資料（#384）在記憶體裡的 PostgreSQL（PGlite）跑真的 migration、真的 repository 和 use case。
 * 考卷用假的打包檔（fakeExamResults），不讀 Marsen 的資料夾，不連任何外部資料庫。
 */

const ROOT = new URL("../../../", import.meta.url);
const DRIZZLE_DIR = new URL("drizzle/", ROOT);
const journal: { entries: { tag: string }[] } = JSON.parse(
  readFileSync(new URL("meta/_journal.json", DRIZZLE_DIR), "utf8"),
);

async function freshDb(): Promise<PGlite> {
  const pg = new PGlite();
  for (const { tag } of journal.entries) {
    const text = readFileSync(new URL(`${tag}.sql`, DRIZZLE_DIR), "utf8");
    for (const stmt of text.split("--> statement-breakpoint"))
      if (stmt.trim()) await pg.exec(stmt);
  }
  return pg;
}

/** PGlite 的 drizzle 沒有 batch（Neon HTTP 才有）：測試裡依序執行（不是交易，只給測試用） */
function dbOf(pg: PGlite): Db {
  const db = drizzle(pg, { schema });
  return Object.assign(db, {
    batch: async (queries: PromiseLike<unknown>[]) => {
      const out: unknown[] = [];
      for (const q of queries) out.push(await q);
      return out;
    },
  }) as unknown as Db;
}

const tmp: string[] = [];
const pgs: PGlite[] = [];
afterAll(async () => {
  for (const d of tmp) rmSync(d, { recursive: true, force: true });
  for (const p of pgs) await p.close();
});

const OWNER = "owner@example.com";
const sample = {
  setJsonText: readFileSync(new URL("tests/fixtures/set.sample.json", ROOT), "utf8"),
  audio: new Uint8Array(readFileSync(new URL("public/landing-demo/audio.mp3", ROOT))),
};

/** 跑一次完整的種子（清空＝換一個新的 PGlite），回傳資料庫的內容（不含 id、時間） */
async function seedOnce(results: string, audioDir: string) {
  let pg: PGlite | null = null;
  const r = await runSeed(
    { SEED_OWNER_EMAIL: OWNER, AUDIO_LOCAL_DIR: audioDir, SEED_QG_RESULTS: results },
    "/repo",
    {
      checkTarget: () => ({ ok: true }),
      loadCandidates,
      log: () => {},
      reset: async () => {
        pg = await freshDb();
        pgs.push(pg);
      },
      seed: (config, plan) => {
        const db = dbOf(pg!);
        return seedDatabase(
          {
            accounts: new DrizzleAccountRepository(db),
            sets: new DrizzleExamSetRepository(db),
            attempts: new DrizzleAttemptRepository(db),
            holdings: new DrizzleHoldingRepository(db),
            storage: new LocalAudioStorage(config.audioDir),
            sha256: new NodeSha256(),
          },
          {
            ownerEmail: config.ownerEmail,
            picks: plan.picks,
            studentHolds: plan.studentHolds,
            readPick: (p) => readExamFiles(p.dir),
            sample,
          },
        );
      },
    },
  );
  if (!r.ok) throw new Error(r.reason);
  const db = pg! as PGlite;
  const accounts = await db.query<{ email: string; roles: string }>(
    `SELECT a.email, string_agg(r.role, ',' ORDER BY r.role) AS roles
     FROM accounts a LEFT JOIN account_roles r ON r.account_id = a.id
     GROUP BY a.email ORDER BY a.email`,
  );
  const sets = await db.query<{
    set_id: string;
    status: string;
    access: string;
    n: number;
  }>(`SELECT set_id, status, access, question_count AS n FROM exam_sets ORDER BY set_id`);
  const holdings = await db.query<{
    email: string;
    set_id: string;
    source: string;
    ref: string;
  }>(
    `SELECT a.email, h.set_id, h.source, h.source_ref AS ref
     FROM exam_set_holdings h JOIN accounts a ON a.id = h.account_id ORDER BY h.source_ref`,
  );
  const audioKeys = await db.query<{ audio_key: string }>(
    `SELECT audio_key FROM exam_sets`,
  );
  return {
    summary: r.summary,
    accounts: accounts.rows,
    sets: sets.rows,
    holdings: holdings.rows,
    audioKeys: audioKeys.rows.map((x) => x.audio_key),
  };
}

describe("dev 種子資料（PGlite）", () => {
  const results = makeFakeResults([
    ...fakeTests(7),
    { setId: "90000099", title: "Test 000 壞掉", broken: "audio" },
  ]);
  const audioDir = mkdtempSync(join(tmpdir(), "seed-audio-"));
  tmp.push(results, audioDir);

  it("帳號、考卷狀態與開放對象、學生的擁有都照設計", async () => {
    const got = await seedOnce(results, audioDir);
    expect(got.accounts).toEqual([
      { email: OWNER, roles: "admin,teacher" },
      { email: SEED_STUDENT_EMAIL, roles: "student" },
      { email: SEED_TEACHER_EMAIL, roles: "teacher" },
    ]);
    expect(got.sets).toEqual([
      { set_id: "90000001", status: "approved", access: "members", n: 40 },
      { set_id: "90000002", status: "approved", access: "members", n: 40 },
      { set_id: "90000003", status: "approved", access: "members", n: 40 },
      { set_id: "90000004", status: "approved", access: "members", n: 40 },
      { set_id: "90000005", status: "approved", access: "members", n: 40 },
      { set_id: "90000006", status: "pending_review", access: "members", n: 40 },
      { set_id: SEED_PUBLIC_SET_ID, status: "approved", access: "public", n: 10 },
    ]);
    expect(got.holdings).toEqual([
      {
        email: SEED_STUDENT_EMAIL,
        set_id: "90000002",
        source: "signup",
        ref: "signup#1",
      },
      {
        email: SEED_STUDENT_EMAIL,
        set_id: "90000003",
        source: "signup",
        ref: "signup#2",
      },
    ]);
    // 錄音都寫進本機資料夾，讀得回來
    const storage = new LocalAudioStorage(audioDir);
    for (const key of got.audioKeys) expect(await storage.get(key)).not.toBeNull();
  }, 60_000);

  it("連跑兩次結果一樣（資料固定、可重複）", async () => {
    const a = await seedOnce(results, audioDir);
    const b = await seedOnce(results, audioDir);
    expect(b.accounts).toEqual(a.accounts);
    expect(b.sets).toEqual(a.sets);
    expect(b.holdings).toEqual(a.holdings);
    expect(b.audioKeys.sort()).toEqual(a.audioKeys.sort());
  }, 60_000);
});
