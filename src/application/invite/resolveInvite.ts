import { can } from "@/domain/account/permission";
import type { AccountRepository } from "@/domain/account/accountRepository";
import { isInviteCode } from "@/domain/invite/inviteCode";
import type { InviteRepository } from "@/domain/invite/inviteRepository";
import { errorReason } from "./errorReason";

/** 登入頁要顯示哪種文字；unknown＝查的時候出錯，不知道有沒有效 */
export type InviteDisplay = "valid" | "invalid" | "unknown";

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

  /**
   * 登入頁用：只決定顯示哪段文字。
   * 已定：邀請流程出錯不影響登入、註冊。這是業務規則要求的隔離，不是怕當掉（同 RecordInvitation、#381 的 rewardOnce）：
   * 帶著邀請 cookie 的人最長 14 天，查碼失敗不能讓他開不了登入頁。例外記 log（不帶碼）後回 unknown。
   */
  async forDisplay(code: string | null): Promise<InviteDisplay> {
    if (code === null) return "invalid";
    try {
      return (await this.execute(code)) ? "valid" : "invalid";
    } catch (e) {
      console.error(
        `[resolveInvite] 登入頁查不到邀請碼有沒有效，照一般登入頁顯示：${errorReason(e, code)}`,
      );
      return "unknown";
    }
  }
}
