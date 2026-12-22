import type { AccountRepository } from "@/domain/account/accountRepository";

/**
 * 登入碼、Google 登入共用的註冊入口：email 已經證明是本人的（收得到信，或 Google 驗過），
 * 有帳號就登入原帳號（角色不動），沒有就建立，角色是學生（＝註冊）。
 * email 須已正規化。同一個 email 同時登入兩次也只建立一個帳號、只有一次 isNew。
 */
export class SignInByEmail {
  constructor(private readonly accounts: AccountRepository) {}

  async execute(verifiedEmail: string): Promise<{ accountId: string; isNew: boolean }> {
    const existing = await this.accounts.findByEmail(verifiedEmail);
    if (existing) return { accountId: existing.id, isNew: false };
    const { account, created } = await this.accounts.createIfAbsent(verifiedEmail);
    if (created) await this.accounts.addRole(account.id, "student");
    return { accountId: account.id, isNew: created };
  }
}
