import type {
  InviteFacts,
  InviteRepository,
  NewInvitation,
} from "@/domain/invite/inviteRepository";

type StoredCode = { code: string; accountId: string; revokedAt: Date | null };

/** 記憶體版邀請 repository（只給測試用）。照資料庫的主鍵、部分唯一索引擋重複。 */
export class InMemoryInviteRepository implements InviteRepository {
  private readonly codes: StoredCode[] = [];
  private readonly invitations = new Map<string, NewInvitation>();

  async activeCodeOf(accountId: string): Promise<string | null> {
    return (
      this.codes.find((c) => c.accountId === accountId && !c.revokedAt)?.code ?? null
    );
  }

  async createCode(accountId: string, code: string): Promise<void> {
    const taken = this.codes.some(
      (c) => c.code === code || (c.accountId === accountId && !c.revokedAt),
    );
    if (!taken) this.codes.push({ code, accountId, revokedAt: null });
  }

  async ownerOfActiveCode(code: string): Promise<string | null> {
    return this.codes.find((c) => c.code === code && !c.revokedAt)?.accountId ?? null;
  }

  async recordInvitation(invitation: NewInvitation): Promise<boolean> {
    if (this.invitations.has(invitation.inviteeId)) return false;
    this.invitations.set(invitation.inviteeId, invitation);
    return true;
  }

  async factsFor(accountId: string): Promise<InviteFacts> {
    return {
      invited: this.invitations.has(accountId),
      friendCount: this.all().filter((i) => i.inviterId === accountId).length,
    };
  }

  /** 測試用：撤銷一個碼（port 沒有撤銷） */
  revoke(code: string, at: Date): void {
    for (const c of this.codes) if (c.code === code) c.revokedAt = at;
  }

  /** 測試用：全部的邀請紀錄 */
  all(): NewInvitation[] {
    return [...this.invitations.values()];
  }
}
