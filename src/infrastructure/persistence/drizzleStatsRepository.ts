import { desc, eq, sql, type SQL } from "drizzle-orm";
import {
  STATS_TIME_ZONE,
  type MonthlySetStats,
  type MonthlyTotals,
} from "@/domain/stats/monthlyStats";
import type { MonthToClose, StatsRepository } from "@/domain/stats/statsRepository";
// 只拿型別：載入 db/client 會連帶載入 env.ts，部署時的清理腳本只有 DATABASE_URL，會啟動失敗
import type { Db } from "@/infrastructure/db/client";
import { examSets, statsMonthly, statsMonthlySets } from "@/infrastructure/db/schema";

const ts = (at: Date): SQL => sql`${at.toISOString()}::timestamptz`;

/** 這個時間點是台灣的哪個月，而且那個月已月結 */
const monthIsClosed = (column: SQL): SQL => sql`EXISTS (
  SELECT 1 FROM stats_monthly m
  WHERE m.month = to_char(${column} AT TIME ZONE ${STATS_TIME_ZONE}::text, 'YYYY-MM')
)`;

/** 每月統計與明細清理（#402）。db 一定要傳進來（見上面 import 的說明）。 */
export class DrizzleStatsRepository implements StatsRepository {
  constructor(private readonly db: Db) {}

  async earliestRecordAt(): Promise<Date | null> {
    const { rows } = await this.db.execute<{ at: string | Date | null }>(sql`
      SELECT least(
        (SELECT min(started_at) FROM exam_attempts),
        (SELECT min(created_at) FROM login_tokens)
      ) AS at`);
    const at = rows[0]?.at;
    return at ? new Date(at) : null;
  }

  async closedMonths(): Promise<string[]> {
    const rows = await this.db
      .select({ month: statsMonthly.month })
      .from(statsMonthly)
      .orderBy(statsMonthly.month);
    return rows.map((r) => r.month);
  }

  /**
   * 一句 SQL 寫兩張表：neon-http 沒有交易，一句本身就是全寫或全沒寫。
   * 每份考卷的列從 closed（這次真的寫進去的月份）接出來，所以已月結的月份兩張表都不會動。
   */
  async closeMonth({ month, from, to, closedAt }: MonthToClose): Promise<boolean> {
    const { rows } = await this.db.execute(sql`
      WITH guest AS (
        SELECT
          a.set_id,
          coalesce(a.guest_id, a.account_id::text) AS who,
          a.score,
          a.total,
          -- 全空白不算交卷（逾時結算的白卷會拉低平均）
          a.submitted_at IS NOT NULL AND EXISTS (
            SELECT 1 FROM jsonb_each_text(a.answers) x WHERE x.value ~ '\\S'
          ) AS submitted
        FROM exam_attempts a
        LEFT JOIN accounts c ON c.id = a.account_id
        WHERE a.started_at >= ${ts(from)} AND a.started_at < ${ts(to)}
          AND (
            (a.account_id IS NULL AND a.guest_id IS NOT NULL)
            -- 考完才註冊、登入時認領走的；管理員和老師的不算
            OR (
              a.started_at < c.created_at
              AND NOT EXISTS (
                SELECT 1 FROM account_roles r
                WHERE r.account_id = c.id AND r.role IN ('admin', 'teacher')
              )
            )
          )
      ),
      logins AS (
        SELECT count(*) AS sent, count(used_at) AS used
        FROM login_tokens
        WHERE created_at >= ${ts(from)} AND created_at < ${ts(to)}
      ),
      closed AS (
        INSERT INTO stats_monthly (month, guest_browsers, login_sent, login_used, closed_at)
        SELECT ${month}::text, (SELECT count(DISTINCT who) FROM guest), sent, used, ${ts(closedAt)}
        FROM logins
        ON CONFLICT (month) DO NOTHING
        RETURNING month
      ),
      per_set AS (
        INSERT INTO stats_monthly_sets
          (month, set_id, guest_started, guest_submitted, score_sum, total_sum, perfect)
        SELECT
          closed.month,
          guest.set_id,
          count(*),
          count(*) FILTER (WHERE submitted),
          coalesce(sum(score) FILTER (WHERE submitted), 0),
          coalesce(sum(total) FILTER (WHERE submitted), 0),
          count(*) FILTER (WHERE submitted AND total > 0 AND score = total)
        FROM closed CROSS JOIN guest
        GROUP BY closed.month, guest.set_id
      )
      SELECT month FROM closed`);
    return rows.length > 0;
  }

  async deleteLoginTokens(before: Date): Promise<number> {
    return this.deleteAndCount(sql`
      DELETE FROM login_tokens t
      WHERE t.created_at < ${ts(before)}
        AND ${monthIsClosed(sql`t.created_at`)}
      RETURNING 1`);
  }

  async deleteGuestAttempts(before: Date): Promise<number> {
    // 帳號和瀏覽器代碼都空的是刪帳號留下來的，不在統計裡，不刪
    return this.deleteAndCount(sql`
      DELETE FROM exam_attempts a
      WHERE a.account_id IS NULL
        AND a.guest_id IS NOT NULL
        AND a.started_at < ${ts(before)}
        AND ${monthIsClosed(sql`a.started_at`)}
      RETURNING 1`);
  }

  private async deleteAndCount(deletion: SQL): Promise<number> {
    const { rows } = await this.db.execute<{ n: number }>(
      sql`WITH deleted AS (${deletion}) SELECT count(*)::int AS n FROM deleted`,
    );
    return Number(rows[0].n);
  }

  async listMonthly(): Promise<MonthlyTotals[]> {
    return this.db
      .select({
        month: statsMonthly.month,
        guestBrowsers: statsMonthly.guestBrowsers,
        loginSent: statsMonthly.loginSent,
        loginUsed: statsMonthly.loginUsed,
      })
      .from(statsMonthly)
      .orderBy(desc(statsMonthly.month));
  }

  async listMonthlySets(): Promise<MonthlySetStats[]> {
    return (
      this.db
        .select({
          month: statsMonthlySets.month,
          setId: statsMonthlySets.setId,
          title: examSets.title,
          guestStarted: statsMonthlySets.guestStarted,
          guestSubmitted: statsMonthlySets.guestSubmitted,
          scoreSum: statsMonthlySets.scoreSum,
          totalSum: statsMonthlySets.totalSum,
          perfect: statsMonthlySets.perfect,
        })
        .from(statsMonthlySets)
        // 不濾 deleted_at：標記刪除的題組仍顯示名稱
        .leftJoin(examSets, eq(examSets.setId, statsMonthlySets.setId))
        .orderBy(desc(statsMonthlySets.month), statsMonthlySets.setId)
    );
  }
}
