import type { InviteRepository } from "@/domain/invite/inviteRepository";
import type { ResolveInvite } from "./resolveInvite";

/**
 * 登入成功後記邀請（#354）：全新的帳號、帶著有效的邀請碼才記一筆；考卷不在這裡發，雙方下次看考卷時發（grantRule.ts）。
 * 已定：記邀請失敗不能讓登入失敗。這時帳號、session 都已經好了，這裡是業務規則要求的隔離，不是怕當掉
 * （同 SubmitExam 的 rewardOnce，#381）：例外記 log 後吞掉，這次邀請就不算。
 */
export class RecordInvitation {
  constructor(
    private readonly resolve: ResolveInvite,
    private readonly invites: Pick<InviteRepository, "recordInvitation">,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: {
    accountId: string;
    isNew: boolean;
    code: string | null;
  }): Promise<void> {
    const { accountId, isNew, code } = input;
    if (!isNew || code === null) return;
    try {
      const invite = await this.resolve.execute(code);
      // 自己邀自己不算（碼的主人一定是舊帳號，正常走不到，再擋一次）
      if (!invite || invite.inviterId === accountId) return;
      await this.invites.recordInvitation({
        inviteeId: accountId,
        inviterId: invite.inviterId,
        code,
        at: this.now(),
      });
    } catch (e) {
      console.error(
        `[recordInvitation] 帳號 ${accountId} 的邀請沒有記到：${reasonOf(e, code)}`,
      );
    }
  }
}

/**
 * 錯誤原因，不帶邀請碼。資料庫套件的錯誤訊息會附上查詢和參數（含碼），真正的原因在最裡層的 cause；
 * 最裡層的訊息萬一還是有碼，再換掉。
 */
function reasonOf(e: unknown, code: string): string {
  let root = e;
  while (root instanceof Error && root.cause !== undefined) root = root.cause;
  const message = root instanceof Error ? root.message : String(root);
  return message.replaceAll(code, "[code]");
}
