import { can } from "@/domain/account/permission";
import type { AccountRepository } from "@/domain/account/accountRepository";
import { isInviteCode } from "@/domain/invite/inviteCode";
import type { InviteRepository } from "@/domain/invite/inviteRepository";

/**
 * 邀請碼現在是誰的（#354）。有效＝格式對、查得到、沒撤銷，而且主人現在還能邀請朋友；其他一律回 null，不分原因。
 * 登入頁（顯示哪種文字）和記邀請（RecordInvitation）共用，兩邊的「有效」才會一樣。
 */
export class ResolveInvite {
  constructor(
    private readonly invites: Pick<InviteRepository, "ownerOfActiveCode">,
    private readonly accounts: Pick<AccountRepository, "findById">,
  ) {}

  async execute(code: string | null): Promise<{ inviterId: string } | null> {
    if (code === null || !isInviteCode(code)) return null;
    const ownerId = await this.invites.ownerOfActiveCode(code);
    if (ownerId === null) return null;
    const owner = await this.accounts.findById(ownerId);
    if (!owner || !can(owner.roles, "inviteFriends")) return null;
    return { inviterId: owner.id };
  }
}
