import type { Account } from "@/domain/account/account";
import {
  plansFor,
  type GrantConfig,
  type GrantEvent,
} from "@/domain/collection/grantRule";
import type { GrantSource } from "@/domain/collection/holding";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import type { InviteRepository } from "@/domain/invite/inviteRepository";

export type GrantOutcome = { source: GrantSource; setIds: string[] };

/**
 * 跑發放規則（#370）：依序跑符合事件的規則，照規則算出的 plan 寫入擁有。
 * 冪等靠資料庫（同一個鍵不重給），所以每次會員看考卷都可以跑。
 * 寫入失敗（資料庫錯誤）不接，交給最終防線。
 */
export class GrantHoldings {
  constructor(
    private readonly holdings: HoldingRepository,
    private readonly config: GrantConfig,
    private readonly invites: Pick<InviteRepository, "factsFor">,
  ) {}

  async handle(event: GrantEvent): Promise<GrantOutcome[]> {
    const out: GrantOutcome[] = [];
    for (const plan of plansFor(event, this.config)) {
      const setIds = await this.holdings.grantRandom(plan);
      if (setIds.length > 0) out.push({ source: plan.source, setIds });
    }
    return out;
  }

  /** 會員看自己的考卷（考卷清單、學生總覽）時跑 */
  async visit(account: Account, at: Date): Promise<GrantOutcome[]> {
    const { invited, friendCount } = await this.invites.factsFor(account.id);
    return this.handle({
      type: "visit",
      accountId: account.id,
      roles: account.roles,
      accountCreatedAt: account.createdAt,
      invited,
      invitedFriends: friendCount,
      at,
    });
  }
}
