import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { PGlite } from "@electric-sql/pglite";
import { drizzle } from "drizzle-orm/pglite";
import { afterAll, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { RunStatsCleanup } from "@/application/stats/runStatsCleanup";
import type { Db } from "@/infrastructure/db/client";
import * as schema from "@/infrastructure/db/schema";
import { DrizzleStatsRepository } from "./drizzleStatsRepository";

/** 在記憶體裡的 PostgreSQL（PGlite）跑真的 migration 和真的 SQL（#402），不連任何外部資料庫。 */
const DRIZZLE_DIR = new URL("../../../drizzle/", import.meta.url);

let pg: PGlite;
let repo: DrizzleStatsRepository;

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
  repo = new DrizzleStatsRepository(drizzle(pg, { schema }) as unknown as Db);
}, 60_000);

afterAll(async () => {
  await pg.close();
});

beforeEach(async () => {
  await pg.exec(
    `TRUNCATE stats_monthly, stats_monthly_sets, exam_attempts, login_tokens, exam_sets, accounts CASCADE`,
  );
});

const at = (iso: string) => new Date(iso);
const cleanup = (now: string) => new RunStatsCleanup(repo).execute({ now: at(now) });

async function addAccount(
  createdAt: string,
  roles: string[] = ["student"],
): Promise<string> {
  const id = randomUUID();
  await pg.query(`INSERT INTO accounts (id, email, created_at) VALUES ($1, $2, $3)`, [
    id,
    `${id}@x.test`,
    createdAt,
  ]);
  for (const role of roles)
    await pg.query(`INSERT INTO account_roles (account_id, role) VALUES ($1, $2)`, [
      id,
      role,
    ]);
  return id;
}

/** 預設：路人、已交卷、答對 6/10 */
async function addAttempt(a: {
  at: string;
  setId?: string;
  guest?: string | null;
  account?: string | null;
  submitted?: boolean;
  answers?: Record<string, string> | null;
  score?: number;
  total?: number;
}): Promise<string> {
  const id = randomUUID();
  const submitted = a.submitted ?? true;
  const answers = a.answers === undefined ? { "1": "gym" } : a.answers;
  await pg.query(
    `INSERT INTO exam_attempts
       (id, set_id, account_id, guest_id, answers, score, total, started_at, submitted_at)
     VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)`,
    [
      id,
      a.setId ?? "s1",
      a.account ?? null,
      a.guest === undefined && !a.account ? "g1" : (a.guest ?? null),
      submitted && answers ? JSON.stringify(answers) : null,
      submitted ? (a.score ?? 6) : null,
      submitted ? (a.total ?? 10) : null,
      a.at,
      submitted ? a.at : null,
    ],
  );
  return id;
}

async function addToken(createdAt: string, used = false): Promise<string> {
  const hash = randomUUID();
  await pg.query(
    `INSERT INTO login_tokens (token_hash, email, expires_at, used_at, created_at)
     VALUES ($1, 'a@x.test', $2, $3, $2)`,
    [hash, createdAt, used ? createdAt : null],
  );
  return hash;
}

const ids = async (table: "exam_attempts" | "login_tokens") => {
  const key = table === "exam_attempts" ? "id" : "token_hash";
  const { rows } = await pg.query<{ k: string }>(
    `SELECT ${key}::text AS k FROM ${table} ORDER BY 1`,
  );
  return rows.map((r) => r.k);
};
const stats = async () => ({
  months: await repo.listMonthly(),
  sets: await repo.listMonthlySets(),
});
const close = (month: string, from: string, to: string) =>
  repo.closeMonth({ month, from: at(from), to: at(to), closedAt: at(to) });
/** 2026 年 10 月（台灣） */
const closeOct = () => close("2026-10", "2026-09-30T16:00:00Z", "2026-10-31T16:00:00Z");

describe("月結的數字（PGlite）", () => {
  it("應該分考卷算開考、交卷、分數、滿分，全空白和沒交卷的不算交卷", async () => {
    const day = "2026-10-15T04:00:00Z";
    await addAttempt({ at: day, guest: "g1", score: 10 });
    await addAttempt({ at: day, guest: "g1", score: 6 });
    await addAttempt({
      at: day,
      guest: "g2",
      score: 0,
      answers: { "1": "", "2": " \n" },
    });
    await addAttempt({ at: day, guest: "g3", submitted: false });
    // 題數 0 不算滿分
    await addAttempt({ at: day, guest: "g3", setId: "s2", score: 0, total: 0 });
    expect(await closeOct()).toBe(true);
    expect(await stats()).toEqual({
      months: [{ month: "2026-10", guestBrowsers: 3, loginSent: 0, loginUsed: 0 }],
      sets: [
        {
          month: "2026-10",
          setId: "s1",
          title: null,
          guestStarted: 4,
          guestSubmitted: 2,
          scoreSum: 16,
          totalSum: 20,
          perfect: 1,
        },
        {
          month: "2026-10",
          setId: "s2",
          title: null,
          guestStarted: 1,
          guestSubmitted: 1,
          scoreSum: 0,
          totalSum: 0,
          perfect: 0,
        },
      ],
    });
  });

  it("應該算進考完才註冊的，不算會員、管理員、老師、刪帳號留下的", async () => {
    const day = "2026-10-15T04:00:00Z";
    const later = "2026-10-16T04:00:00Z";
    const before = "2026-10-01T04:00:00Z";
    await addAttempt({ at: day, account: await addAccount(later) });
    await addAttempt({ at: day, account: await addAccount(later, []) });
    await addAttempt({ at: day, account: await addAccount(before) });
    await addAttempt({
      at: day,
      account: await addAccount(later, ["student", "teacher"]),
    });
    await addAttempt({ at: day, account: await addAccount(later, ["admin"]) });
    await addAttempt({ at: day, guest: null });
    await closeOct();
    const { months, sets } = await stats();
    expect(months[0].guestBrowsers).toBe(2);
    expect(sets).toHaveLength(1);
    expect(sets[0].guestStarted).toBe(2);
  });

  it("應該照台灣時區切月份：1 號 00:00 算這個月，下個月 1 號 00:00 不算", async () => {
    for (const t of [
      "2026-09-30T15:59:59.999Z",
      "2026-09-30T16:00:00Z",
      "2026-10-31T15:59:59.999Z",
      "2026-10-31T16:00:00Z",
    ]) {
      await addAttempt({ at: t });
      await addToken(t, t.endsWith(":00Z"));
    }
    await closeOct();
    const { months, sets } = await stats();
    expect(months[0]).toMatchObject({ loginSent: 2, loginUsed: 1 });
    expect(sets[0].guestStarted).toBe(2);
  });

  it("沒有資料的月份應該寫一筆 0，沒有考卷的列", async () => {
    await closeOct();
    expect(await stats()).toEqual({
      months: [{ month: "2026-10", guestBrowsers: 0, loginSent: 0, loginUsed: 0 }],
      sets: [],
    });
  });

  it("已月結的月份應該兩張表都不動", async () => {
    await addAttempt({ at: "2026-10-15T04:00:00Z" });
    await closeOct();
    const first = await stats();
    await addAttempt({ at: "2026-10-15T04:00:00Z", setId: "s2" });
    await addToken("2026-10-15T04:00:00Z");
    expect(await closeOct()).toBe(false);
    expect(await stats()).toEqual(first);
  });

  it("第二張表寫失敗時，兩張表都不應該寫進去", async () => {
    await addAttempt({ at: "2026-10-15T04:00:00Z" });
    await pg.exec(
      `ALTER TABLE stats_monthly_sets ADD CONSTRAINT boom CHECK (guest_started < 0)`,
    );
    try {
      await expect(closeOct()).rejects.toThrow();
      expect(await stats()).toEqual({ months: [], sets: [] });
    } finally {
      await pg.exec(`ALTER TABLE stats_monthly_sets DROP CONSTRAINT boom`);
    }
    // 修好後再跑就補上
    expect(await closeOct()).toBe(true);
    expect((await stats()).sets).toHaveLength(1);
  });

  it("標記刪除的題組應該還有名稱", async () => {
    const uploader = await addAccount("2026-01-01T00:00:00Z", ["admin"]);
    await pg.query(
      `INSERT INTO exam_sets (set_id, title, topic, question_count, paper, timing, audio_key,
         ai_verdict, status, access, uploaded_by, uploaded_at, deleted_at)
       VALUES ('s1', '健身房', 't', 10, '{}', '{"totalSeconds":60,"events":[]}', 'k', 'pass',
         'approved', 'unlisted', $1, now(), now())`,
      [uploader],
    );
    await addAttempt({ at: "2026-10-15T04:00:00Z" });
    await closeOct();
    expect((await stats()).sets[0].title).toBe("健身房");
  });

  it("統計表只有數字、月份、考卷編號和月結時間的欄位", async () => {
    const { rows } = await pg.query<{ c: string }>(
      `SELECT table_name || '.' || column_name || ':' || data_type AS c
       FROM information_schema.columns WHERE table_name LIKE 'stats%'
         AND data_type <> 'integer' ORDER BY 1`,
    );
    expect(rows.map((r) => r.c)).toEqual([
      "stats_monthly.closed_at:timestamp with time zone",
      "stats_monthly.month:text",
      "stats_monthly_sets.month:text",
      "stats_monthly_sets.set_id:text",
    ]);
  });
});

describe("刪除過期明細（PGlite）", () => {
  it("直接呼叫刪除：月份還沒月結，過期的也一筆都不刪", async () => {
    await addAttempt({ at: "2020-01-15T00:00:00Z" });
    await addToken("2020-01-15T00:00:00Z");
    // 只有隔壁月份已月結
    await close("2020-02", "2020-01-31T16:00:00Z", "2020-02-29T16:00:00Z");
    const far = at("2030-01-01T00:00:00Z");
    expect(await repo.deleteGuestAttempts(far)).toBe(0);
    expect(await repo.deleteLoginTokens(far)).toBe(0);
    expect(await ids("exam_attempts")).toHaveLength(1);
    expect(await ids("login_tokens")).toHaveLength(1);
  });

  it("所屬月份照台灣時區看：UTC 還在 9 月、台灣已經 10 月的，10 月月結了才刪", async () => {
    await addAttempt({ at: "2026-09-30T16:00:00Z" });
    const keep = await addAttempt({ at: "2026-09-30T15:59:59Z" });
    await addToken("2026-09-30T16:00:00Z");
    const keepToken = await addToken("2026-09-30T15:59:59Z");
    await closeOct();
    const far = at("2030-01-01T00:00:00Z");
    expect(await repo.deleteGuestAttempts(far)).toBe(1);
    expect(await repo.deleteLoginTokens(far)).toBe(1);
    expect(await ids("exam_attempts")).toEqual([keep]);
    expect(await ids("login_tokens")).toEqual([keepToken]);
  });

  it("路人作答只刪滿 2 年、沒有帳號、有瀏覽器代碼的", async () => {
    const now = "2028-12-20T03:00:00.000Z";
    await addAttempt({ at: "2026-12-20T02:59:59.999Z" }); // 剛過 2 年
    const kept = [
      await addAttempt({ at: "2026-12-20T03:00:00.000Z" }), // 剛好 2 年，還不刪
      await addAttempt({ at: "2028-12-19T00:00:00Z" }),
      await addAttempt({
        at: "2026-10-15T00:00:00Z",
        account: await addAccount("2026-01-01T00:00:00Z"),
      }), // 會員
      await addAttempt({
        at: "2026-10-15T00:00:00Z",
        account: await addAccount("2026-10-16T00:00:00Z"),
      }), // 已認領
      await addAttempt({ at: "2026-10-15T00:00:00Z", guest: null }), // 刪帳號留下的
    ].sort();
    const r = await cleanup(now);
    expect(r.guestAttemptsDeleted).toBe(1);
    expect(await ids("exam_attempts")).toEqual(kept);
  });

  it("登入碼只刪滿 180 天的，用過沒用過都刪", async () => {
    const now = "2027-06-29T03:00:00.000Z"; // 180 天前是 2026-12-31T03:00:00Z
    await addToken("2026-12-31T02:59:59.999Z", true);
    await addToken("2026-10-15T00:00:00Z");
    const kept = [
      await addToken("2026-12-31T03:00:00.000Z"),
      await addToken("2027-06-28T00:00:00Z"),
    ].sort();
    const r = await cleanup(now);
    expect(r.loginTokensDeleted).toBe(2);
    expect(await ids("login_tokens")).toEqual(kept);
  });

  it("其他資料表應該一列都不變", async () => {
    const account = await addAccount("2020-01-01T00:00:00Z", ["admin", "student"]);
    await pg.query(
      `INSERT INTO exam_sets (set_id, title, topic, question_count, paper, timing, audio_key,
         ai_verdict, status, access, uploaded_by, uploaded_at)
       VALUES ('s1', 't', 't', 10, '{}', '{"totalSeconds":60,"events":[]}', 'k', 'pass',
         'approved', 'members', $1, '2020-01-01')`,
      [account],
    );
    await pg.query(
      `INSERT INTO exam_set_privates (set_id, answers, provenance) VALUES ('s1', '{}', '{}')`,
    );
    await pg.query(
      `INSERT INTO exam_set_reviews (set_id, reviewer_id, decision, reviewed_at)
       VALUES ('s1', $1, 'approved', '2020-01-01')`,
      [account],
    );
    await pg.query(
      `INSERT INTO exam_review_log (set_id, set_title, reviewer_id, decision, reviewed_at)
       VALUES ('s1', 't', $1, 'approved', '2020-01-01')`,
      [account],
    );
    await pg.query(
      `INSERT INTO exam_set_holdings (account_id, set_id, scope, source, acquired_at)
       VALUES ($1, 's1', 'full', 'legacy', '2020-01-01')`,
      [account],
    );
    await pg.query(
      `INSERT INTO invite_codes (code, account_id, created_at) VALUES ('c', $1, '2020-01-01')`,
      [account],
    );
    await pg.query(
      `INSERT INTO invitations (invitee_id, inviter_id, code, created_at)
       VALUES ($1, $1, 'c', '2020-01-01')`,
      [account],
    );
    await addAttempt({ at: "2020-01-15T00:00:00Z" });
    await addToken("2020-01-15T00:00:00Z");

    const { rows: tables } = await pg.query<{ t: string }>(
      `SELECT table_name AS t FROM information_schema.tables
       WHERE table_schema = 'public' ORDER BY 1`,
    );
    const touched = [
      "exam_attempts",
      "login_tokens",
      "stats_monthly",
      "stats_monthly_sets",
    ];
    const others = tables.map((r) => r.t).filter((t) => !touched.includes(t));
    const dump = async () => {
      const out: Record<string, unknown[]> = {};
      for (const t of others) out[t] = (await pg.query(`SELECT * FROM "${t}"`)).rows;
      return out;
    };
    const before = await dump();
    // 每張表都有資料，才驗得到「沒被刪」
    expect(others.filter((t) => before[t].length === 0)).toEqual([]);

    const r = await cleanup("2026-12-24T00:00:00Z");
    expect(r).toMatchObject({ loginTokensDeleted: 1, guestAttemptsDeleted: 1 });
    expect(await dump()).toEqual(before);
  });
});

describe("整套清理（PGlite）", () => {
  const seed = async () => {
    await addAttempt({ at: "2024-10-15T04:00:00Z", score: 10 });
    await addAttempt({ at: "2024-12-15T04:00:00Z", setId: "s2" });
    await addToken("2024-11-15T04:00:00Z", true);
  };

  it("連跑兩次，第二次不月結也不刪，數字不變", async () => {
    await seed();
    const first = await cleanup("2026-12-24T00:00:00Z");
    expect(first.closedMonths[0]).toBe("2024-10");
    expect(first.closedMonths.at(-1)).toBe("2026-11");
    expect(first.closedMonths).toHaveLength(26);
    expect(first).toMatchObject({ loginTokensDeleted: 1, guestAttemptsDeleted: 2 });
    const numbers = await stats();
    expect(await cleanup("2026-12-24T00:00:00Z")).toEqual({
      closedMonths: [],
      loginTokensDeleted: 0,
      guestAttemptsDeleted: 0,
    });
    expect(await stats()).toEqual(numbers);
  });

  it("月結到一半失敗：一筆都不刪；再跑一次補完，數字跟一次做完的一樣", async () => {
    await seed();
    await cleanup("2026-12-24T00:00:00Z");
    const expected = await stats();

    await pg.exec(
      `TRUNCATE stats_monthly, stats_monthly_sets, exam_attempts, login_tokens`,
    );
    await seed();
    await pg.exec(
      `ALTER TABLE stats_monthly_sets ADD CONSTRAINT boom CHECK (month < '2024-12')`,
    );
    try {
      await expect(cleanup("2026-12-24T00:00:00Z")).rejects.toThrow();
      expect((await stats()).months.map((m) => m.month)).toEqual(["2024-11", "2024-10"]);
      expect(await ids("exam_attempts")).toHaveLength(2);
      expect(await ids("login_tokens")).toHaveLength(1);
    } finally {
      await pg.exec(`ALTER TABLE stats_monthly_sets DROP CONSTRAINT boom`);
    }
    const again = await cleanup("2026-12-24T00:00:00Z");
    expect(again.closedMonths[0]).toBe("2024-12");
    expect(again).toMatchObject({ loginTokensDeleted: 1, guestAttemptsDeleted: 2 });
    expect(await stats()).toEqual(expected);
  });

  it("完全沒有資料時什麼都不寫", async () => {
    expect((await cleanup("2026-12-24T00:00:00Z")).closedMonths).toEqual([]);
    expect(await stats()).toEqual({ months: [], sets: [] });
  });
});
