import { randomUUID } from "node:crypto";
import { inArray, like, or, sql } from "drizzle-orm";
import { STATS_TIME_ZONE } from "@/domain/stats/monthlyStats";
import { monthOf, monthRange, shiftMonth } from "@/application/shared/month";
import type { MonthlyStatsView } from "@/application/stats/getMonthlyStats";
import type { Db } from "@/infrastructure/db/client";
import {
  accountRoles,
  accounts,
  examAttempts,
  loginTokens,
  statsMonthly,
  statsMonthlySets,
} from "@/infrastructure/db/schema";

/**
 * 驗收統計與清理用的假資料（#402，pnpm stats:demo，只給 dev）。
 * 每一筆都有記號：瀏覽器代碼、考卷編號、登入碼是 stats-demo-…，email 是 stats-demo…@example.com。
 * 日期取那個月 15 日中午（台灣），任何一天跑都落在同一組月份，也不會剛好卡在期限上。
 */
const MARK = "stats-demo";
const SET_A = `${MARK}-a`;
const SET_B = `${MARK}-b`;
const OLD = -26; // 超過 2 年
const YEAR_AGO = -12;
const LOGIN_OLD = -8; // 超過 180 天
const LOGIN_RECENT = -3;
const PAST_MONTHS = [OLD, YEAR_AGO, LOGIN_OLD, LOGIN_RECENT];

const DAY_MS = 24 * 60 * 60 * 1000;
const FILLED = { "1": "demo" };
const BLANK = { "1": "", "2": " " };

type AttemptRow = {
  setId: string;
  score?: number;
  answers?: Record<string, string>;
};

type Group = {
  key: string;
  label: string;
  /** 清理後還在不在 */
  kept: boolean;
  /** 幾個月前；0＝現在 */
  month: number;
} & (
  | {
      kind: "attempt";
      /** 有帳號的：帳號比開考晚幾天建立（負的＝早），和角色 */
      account?: { createdAfterDays: number; role: "student" | "teacher" };
      /** 沒有 score＝沒交卷；每份 10 題 */
      rows: AttemptRow[];
    }
  | { kind: "token"; rows: { used: boolean }[] }
);

const TOTAL = 10;

const GROUPS: Group[] = [
  {
    key: "perfect",
    label: "26 個月前，路人，滿分",
    kind: "attempt",
    month: OLD,
    kept: false,
    rows: [{ setId: SET_A, score: 10 }],
  },
  {
    key: "partial",
    label: "26 個月前，路人，沒滿分（同一個瀏覽器）",
    kind: "attempt",
    month: OLD,
    kept: false,
    rows: [
      { setId: SET_A, score: 6 },
      { setId: SET_B, score: 4 },
    ],
  },
  {
    key: "blank",
    label: "26 個月前，路人，交白卷",
    kind: "attempt",
    month: OLD,
    kept: false,
    rows: [{ setId: SET_B, score: 0, answers: BLANK }],
  },
  {
    key: "unsubmitted",
    label: "26 個月前，路人，沒交卷",
    kind: "attempt",
    month: OLD,
    kept: false,
    rows: [{ setId: SET_B }],
  },
  {
    key: "claimed",
    label: "26 個月前，考完才註冊、已認領",
    kind: "attempt",
    month: OLD,
    kept: true,
    account: { createdAfterDays: 1, role: "student" },
    rows: [{ setId: SET_A, score: 8 }],
  },
  {
    key: "member",
    label: "26 個月前，會員",
    kind: "attempt",
    month: OLD,
    kept: true,
    account: { createdAfterDays: -30, role: "student" },
    rows: [{ setId: SET_A, score: 10 }],
  },
  {
    key: "teacher",
    label: "26 個月前，老師",
    kind: "attempt",
    month: OLD,
    kept: true,
    account: { createdAfterDays: 1, role: "teacher" },
    rows: [{ setId: SET_A, score: 10 }],
  },
  {
    key: "year",
    label: "12 個月前，路人（沒滿 2 年）",
    kind: "attempt",
    month: YEAR_AGO,
    kept: true,
    rows: [{ setId: SET_B, score: 5 }],
  },
  {
    key: "now",
    label: "現在，路人（這個月還沒月結）",
    kind: "attempt",
    month: 0,
    kept: true,
    rows: [{ setId: SET_A, score: 7 }],
  },
  {
    key: "login-old",
    label: "8 個月前，登入碼（1 筆用過、1 筆沒用）",
    kind: "token",
    month: LOGIN_OLD,
    kept: false,
    rows: [{ used: true }, { used: false }],
  },
  {
    key: "login-recent",
    label: "3 個月前，登入碼（沒滿 180 天）",
    kind: "token",
    month: LOGIN_RECENT,
    kept: true,
    rows: [{ used: false }],
  },
];

const idOf = (g: Group) => `${MARK}-${g.key}`;
const emailOf = (g: Group) => `${idOf(g)}@example.com`;

function dateOf(g: Group, now: Date): Date {
  if (g.month === 0) return now;
  const month = shiftMonth(monthOf(now, STATS_TIME_ZONE), g.month);
  const start = monthRange(month, STATS_TIME_ZONE)!.from.getTime();
  return new Date(start + 14.5 * DAY_MS);
}

const demoAttempts = or(
  like(examAttempts.setId, `${MARK}-%`),
  like(examAttempts.guestId, `${MARK}-%`),
);
const demoTokens = like(loginTokens.email, `${MARK}-%@example.com`);
const demoAccounts = like(accounts.email, `${MARK}-%@example.com`);

/** 刪掉上次的假資料，和假資料那幾個月的統計（要重新月結才會有數字）；其他資料不動 */
async function removeDemo(db: Db, now: Date): Promise<void> {
  await db.delete(examAttempts).where(demoAttempts);
  await db.delete(loginTokens).where(demoTokens);
  await db.delete(accounts).where(demoAccounts); // 角色跟著刪
  const thisMonth = monthOf(now, STATS_TIME_ZONE);
  const months = await db
    .selectDistinct({ month: statsMonthlySets.month })
    .from(statsMonthlySets)
    .where(like(statsMonthlySets.setId, `${MARK}-%`));
  const all = [
    ...months.map((m) => m.month),
    ...PAST_MONTHS.map((n) => shiftMonth(thisMonth, n)),
  ];
  await db.delete(statsMonthlySets).where(inArray(statsMonthlySets.month, all));
  await db.delete(statsMonthly).where(inArray(statsMonthly.month, all));
}

/** 塞假資料；重跑會先清掉上次的 */
export async function insertStatsDemo(db: Db, now: Date): Promise<void> {
  await removeDemo(db, now);
  for (const g of GROUPS) {
    const at = dateOf(g, now);
    if (g.kind === "token") {
      await db.insert(loginTokens).values(
        g.rows.map((r, i) => ({
          // 不是雜湊值、也已過期，不可能拿來登入
          tokenHash: `${idOf(g)}-${i + 1}`,
          email: emailOf(g),
          createdAt: at,
          expiresAt: at,
          usedAt: r.used ? at : null,
        })),
      );
      continue;
    }
    let accountId: string | null = null;
    if (g.account) {
      accountId = randomUUID();
      const createdAt = new Date(at.getTime() + g.account.createdAfterDays * DAY_MS);
      await db.insert(accounts).values({ id: accountId, email: emailOf(g), createdAt });
      await db.insert(accountRoles).values({ accountId, role: g.account.role });
    }
    await db.insert(examAttempts).values(
      g.rows.map((r) => {
        const submitted = r.score !== undefined;
        return {
          setId: r.setId,
          accountId,
          guestId: accountId ? null : idOf(g),
          answers: submitted ? (r.answers ?? FILLED) : null,
          score: r.score ?? null,
          total: submitted ? TOTAL : null,
          results: submitted ? [] : null,
          startedAt: at,
          submittedAt: submitted ? at : null,
        };
      }),
    );
  }
}

/** 塞了什麼、清理後應該怎樣 */
export function statsDemoPlan(): {
  groups: { label: string; rows: number; kept: boolean }[];
  loginTokensToDelete: number;
  guestAttemptsToDelete: number;
} {
  const toDelete = (kind: Group["kind"]) =>
    GROUPS.filter((g) => g.kind === kind && !g.kept).reduce(
      (n, g) => n + g.rows.length,
      0,
    );
  return {
    groups: GROUPS.map((g) => ({ label: g.label, rows: g.rows.length, kept: g.kept })),
    loginTokensToDelete: toDelete("token"),
    guestAttemptsToDelete: toDelete("attempt"),
  };
}

/** 清理後統計頁應該看到的數字（只算假資料；沒列的月份都是 0） */
export function statsDemoExpected(now: Date): MonthlyStatsView {
  const month = (n: number) => shiftMonth(monthOf(now, STATS_TIME_ZONE), n);
  const none = { started: 0, submitted: 0, averageRate: null, perfect: 0 };
  const noLogin = { loginSent: 0, loginUsed: 0 };
  return {
    months: [
      {
        month: month(LOGIN_RECENT),
        guestBrowsers: 0,
        loginSent: 1,
        loginUsed: 0,
        ...none,
      },
      { month: month(LOGIN_OLD), guestBrowsers: 0, loginSent: 2, loginUsed: 1, ...none },
      {
        month: month(YEAR_AGO),
        guestBrowsers: 1,
        ...noLogin,
        started: 1,
        submitted: 1,
        averageRate: 0.5,
        perfect: 0,
      },
      {
        month: month(OLD),
        guestBrowsers: 5,
        ...noLogin,
        started: 6,
        submitted: 4,
        averageRate: 0.7,
        perfect: 1,
      },
    ],
    sets: [
      {
        month: month(YEAR_AGO),
        setId: SET_B,
        title: null,
        started: 1,
        submitted: 1,
        averageRate: 0.5,
        perfect: 0,
      },
      {
        month: month(OLD),
        setId: SET_A,
        title: null,
        started: 3,
        submitted: 3,
        averageRate: 0.8,
        perfect: 1,
      },
      {
        month: month(OLD),
        setId: SET_B,
        title: null,
        started: 3,
        submitted: 1,
        averageRate: 0.4,
        perfect: 0,
      },
    ],
  };
}

export type StatsDemoCheck = {
  label: string;
  inserted: number;
  left: number;
  expected: number;
  ok: boolean;
};

/** 每一組還剩幾筆，跟清理後應該剩的比 */
export async function checkStatsDemo(db: Db): Promise<StatsDemoCheck[]> {
  const out: StatsDemoCheck[] = [];
  for (const g of GROUPS) {
    const [row] =
      g.kind === "token"
        ? await db
            .select({ n: sql<number>`count(*)::int` })
            .from(loginTokens)
            .where(sql`${loginTokens.email} = ${emailOf(g)}`)
        : await db
            .select({ n: sql<number>`count(*)::int` })
            .from(examAttempts)
            .leftJoin(accounts, sql`${accounts.id} = ${examAttempts.accountId}`)
            .where(
              sql`${examAttempts.guestId} = ${idOf(g)} OR ${accounts.email} = ${emailOf(g)}`,
            );
    const left = Number(row.n);
    const expected = g.kept ? g.rows.length : 0;
    out.push({
      label: g.label,
      inserted: g.rows.length,
      left,
      expected,
      ok: left === expected,
    });
  }
  return out;
}
