import { and, eq, isNull, sql } from "drizzle-orm";
import type {
  InviteFacts,
  InviteRepository,
  NewInvitation,
} from "@/domain/invite/inviteRepository";
import { createDb, type Db } from "@/infrastructure/db/client";
import { invitations, inviteCodes } from "@/infrastructure/db/schema";

export class DrizzleInviteRepository implements InviteRepository {
  constructor(private readonly db: Db = createDb()) {}

  async activeCodeOf(accountId: string): Promise<string | null> {
    // 部分唯一索引保證最多一筆
    const rows = await this.db
      .select({ code: inviteCodes.code })
      .from(inviteCodes)
      .where(and(eq(inviteCodes.accountId, accountId), isNull(inviteCodes.revokedAt)))
      .limit(1);
    return rows[0]?.code ?? null;
  }

  async createCode(accountId: string, code: string, at: Date): Promise<void> {
    await this.db
      .insert(inviteCodes)
      .values({ code, accountId, createdAt: at })
      .onConflictDoNothing();
  }

  async ownerOfActiveCode(code: string): Promise<string | null> {
    const rows = await this.db
      .select({ accountId: inviteCodes.accountId })
      .from(inviteCodes)
      .where(and(eq(inviteCodes.code, code), isNull(inviteCodes.revokedAt)))
      .limit(1);
    return rows[0]?.accountId ?? null;
  }

  async recordInvitation(invitation: NewInvitation): Promise<boolean> {
    const { inviteeId, inviterId, code, at } = invitation;
    const rows = await this.db
      .insert(invitations)
      .values({ inviteeId, inviterId, code, createdAt: at })
      .onConflictDoNothing()
      .returning({ inviteeId: invitations.inviteeId });
    return rows.length > 0;
  }

  async factsFor(accountId: string): Promise<InviteFacts> {
    const result = await this.db.execute<{ invited: boolean; friend_count: number }>(sql`
      SELECT
        EXISTS (SELECT 1 FROM invitations WHERE invitee_id = ${accountId}) AS invited,
        (SELECT count(*)::int FROM invitations WHERE inviter_id = ${accountId}) AS friend_count`);
    const row = result.rows[0];
    return { invited: row.invited, friendCount: row.friend_count };
  }
}
