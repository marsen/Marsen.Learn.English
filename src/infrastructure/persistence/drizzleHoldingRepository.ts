import { and, eq, inArray, isNull, sql } from "drizzle-orm";
import type { HeldExam } from "@/domain/collection/accountHoldings";
import type { GrantPlan } from "@/domain/collection/grantRule";
import type { GrantSource, HoldingSource, NewHolding } from "@/domain/collection/holding";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import type { GrantedHolding } from "@/domain/collection/newExams";
import { GRANT_SOURCES, isHoldingSource } from "@/domain/collection/holding";
import { createDb, type Db } from "@/infrastructure/db/client";
import { examSetHoldings, examSets } from "@/infrastructure/db/schema";

/**
 * 可解鎖池的條件（跟 domain/collection/pool.ts 的 isUnlockable 同一個規則；兩邊用同一組案例測，
 * 見 holdingRepository.cases.ts）：上架、沒刪除、沒被老師退回，而且這個帳號還沒有效擁有
 */
const unlockableFor = (accountId: string) => sql`
  s.access = 'members' AND s.deleted_at IS NULL AND s.status <> 'rejected'
  AND NOT EXISTS (
    SELECT 1 FROM exam_set_holdings h
    WHERE h.account_id = ${accountId} AND h.set_id = s.set_id
      AND h.scope = 'full' AND h.released_at IS NULL)`;

export class DrizzleHoldingRepository implements HoldingRepository {
  constructor(private readonly db: Db = createDb()) {}

  async grant(holding: NewHolding): Promise<boolean> {
    // 已有有效的一筆時撞部分唯一索引，什麼都不寫（同時寫入也只會有一筆）
    const rows = await this.db
      .insert(examSetHoldings)
      .values(holding)
      .onConflictDoNothing()
      .returning({ id: examSetHoldings.id });
    return rows.length > 0;
  }

  async activeSetIds(accountId: string): Promise<Set<string>> {
    const rows = await this.db
      .select({ setId: examSetHoldings.setId })
      .from(examSetHoldings)
      .where(
        and(
          eq(examSetHoldings.accountId, accountId),
          eq(examSetHoldings.scope, "full"),
          isNull(examSetHoldings.releasedAt),
        ),
      );
    return new Set(rows.map((r) => r.setId));
  }

  async activeSources(accountId: string): Promise<Map<string, HoldingSource>> {
    const rows = await this.db
      .select({ setId: examSetHoldings.setId, source: examSetHoldings.source })
      .from(examSetHoldings)
      .where(
        and(
          eq(examSetHoldings.accountId, accountId),
          eq(examSetHoldings.scope, "full"),
          isNull(examSetHoldings.releasedAt),
        ),
      );
    return new Map(
      rows.flatMap((r) => (isHoldingSource(r.source) ? [[r.setId, r.source]] : [])),
    );
  }

  /**
   * 一句 SQL 做完挑選和寫入（neon-http 沒有互動式交易）：
   * - free_keys：還沒用過的冪等鍵 `${eventKey}#k`（補到 count 份）
   * - picks：可解鎖池隨機挑，最多 free_keys 那麼多份
   * - 帳號有 unlessHolds 的來源就整批不寫
   * - 同時跑兩次：撞冪等索引或有效擁有索引就略過（ON CONFLICT DO NOTHING 不指定 target，兩個索引都算）
   */
  async grantRandom(plan: GrantPlan): Promise<string[]> {
    const unless =
      plan.unlessHolds.length === 0
        ? sql``
        : sql`WHERE NOT EXISTS (
            SELECT 1 FROM exam_set_holdings h
            WHERE h.account_id = ${plan.accountId}
              AND h.source IN (${sql.join(
                plan.unlessHolds.map((s) => sql`${s}`),
                sql`, `,
              )}))`;
    const result = await this.db.execute<{ set_id: string }>(sql`
      WITH free_keys AS (
        SELECT k, row_number() OVER (ORDER BY k) AS i
        FROM generate_series(1, ${plan.count}::int) AS k
        WHERE NOT EXISTS (
          SELECT 1 FROM exam_set_holdings h
          WHERE h.account_id = ${plan.accountId} AND h.source = ${plan.source}
            AND h.source_ref = ${plan.eventKey} || '#' || k)
      ),
      picks AS (
        SELECT set_id, row_number() OVER () AS i FROM (
          SELECT s.set_id FROM exam_sets s
          WHERE ${unlockableFor(plan.accountId)}
          ORDER BY random()
          LIMIT (SELECT count(*) FROM free_keys)
        ) r
      )
      INSERT INTO exam_set_holdings (account_id, set_id, scope, source, source_ref, acquired_at)
      SELECT ${plan.accountId}::uuid, p.set_id, 'full', ${plan.source},
        ${plan.eventKey} || '#' || f.k, ${plan.acquiredAt.toISOString()}::timestamptz
      FROM picks p JOIN free_keys f ON f.i = p.i
      ${unless}
      ON CONFLICT DO NOTHING
      RETURNING set_id`);
    return result.rows.map((r) => r.set_id);
  }

  async findGrant(
    accountId: string,
    source: GrantSource,
    sourceRef: string,
  ): Promise<{ setId: string; acquiredAt: Date } | null> {
    // 冪等鍵（帳號、來源、source_ref）有唯一索引，最多一筆
    const rows = await this.db
      .select({ setId: examSetHoldings.setId, acquiredAt: examSetHoldings.acquiredAt })
      .from(examSetHoldings)
      .where(
        and(
          eq(examSetHoldings.accountId, accountId),
          eq(examSetHoldings.source, source),
          eq(examSetHoldings.sourceRef, sourceRef),
        ),
      )
      .limit(1);
    return rows[0] ?? null;
  }

  async hasUnlockable(accountId: string): Promise<boolean> {
    const result = await this.db.execute<{ ok: boolean }>(sql`
      SELECT EXISTS (SELECT 1 FROM exam_sets s WHERE ${unlockableFor(accountId)}) AS ok`);
    return result.rows[0]?.ok === true;
  }

  async activeGrants(accountId: string): Promise<GrantedHolding[]> {
    const rows = await this.db
      .select({
        setId: examSetHoldings.setId,
        source: examSetHoldings.source,
        notifiedAt: examSetHoldings.notifiedAt,
      })
      .from(examSetHoldings)
      .where(
        and(
          eq(examSetHoldings.accountId, accountId),
          eq(examSetHoldings.scope, "full"),
          isNull(examSetHoldings.releasedAt),
          inArray(examSetHoldings.source, [...GRANT_SOURCES]),
        ),
      )
      .orderBy(examSetHoldings.acquiredAt, examSetHoldings.setId);
    // 查詢條件只撈 GRANT_SOURCES，型別收窄成 GrantSource
    return rows.map((r) => ({ ...r, source: r.source as GrantSource }));
  }

  async markNotified(
    accountId: string,
    setIds: readonly string[],
    at: Date,
  ): Promise<void> {
    if (setIds.length === 0) return;
    await this.db
      .update(examSetHoldings)
      .set({ notifiedAt: at })
      .where(
        and(
          eq(examSetHoldings.accountId, accountId),
          inArray(examSetHoldings.setId, [...setIds]),
          isNull(examSetHoldings.notifiedAt),
        ),
      );
  }

  async listActive(): Promise<HeldExam[]> {
    // 標題用 LEFT JOIN：已刪除的題組資料列還在，照樣有標題
    const rows = await this.db
      .select({
        accountId: examSetHoldings.accountId,
        setId: examSetHoldings.setId,
        title: examSets.title,
        source: examSetHoldings.source,
        acquiredAt: examSetHoldings.acquiredAt,
      })
      .from(examSetHoldings)
      .leftJoin(examSets, eq(examSets.setId, examSetHoldings.setId))
      .where(and(eq(examSetHoldings.scope, "full"), isNull(examSetHoldings.releasedAt)))
      .orderBy(examSetHoldings.acquiredAt, examSetHoldings.setId);
    return rows.map((r) => ({ ...r, source: r.source as HoldingSource }));
  }
}
