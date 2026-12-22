import { can } from "@/domain/account/permission";
import { INVITE_CODE_LENGTH } from "@/domain/invite/inviteCode";
import type { InviteRepository } from "@/domain/invite/inviteRepository";
import type { SecretTokens } from "@/application/auth/ports";
import { rolesOf, type Actor } from "@/application/shared/actor";

/**
 * 自己的邀請碼（#354）：第一次看時產生，之後都是同一個。不能邀請朋友的（路人、純老師、純管理員）回 null，也不產生。
 * 同時開兩個分頁：只有一個寫得進去，寫完再查一次，兩邊拿到的一樣。
 */
export class GetMyInviteCode {
  constructor(
    private readonly invites: Pick<InviteRepository, "activeCodeOf" | "createCode">,
    private readonly secrets: Pick<SecretTokens, "generate">,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: { actor: Actor }): Promise<string | null> {
    const { actor } = input;
    if (!actor || !can(rolesOf(actor), "inviteFriends")) return null;
    const existing = await this.invites.activeCodeOf(actor.id);
    if (existing) return existing;
    await this.invites.createCode(
      actor.id,
      // generate() 是 32 bytes 的 base64url，取前 12 字＝72 bit 隨機
      this.secrets.generate().slice(0, INVITE_CODE_LENGTH),
      this.now(),
    );
    const created = await this.invites.activeCodeOf(actor.id);
    if (!created) throw new Error(`帳號 ${actor.id} 的邀請碼沒有寫進去`);
    return created;
  }
}
